package com.paper236.attendance.face

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.ImageFormat
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.Rect
import android.graphics.YuvImage
import androidx.camera.core.ImageProxy
import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.face.Face
import com.google.mlkit.vision.face.FaceDetection
import com.google.mlkit.vision.face.FaceDetectorOptions
import com.google.mlkit.vision.face.FaceLandmark
import com.paper236.attendance.core.Alignment
import com.paper236.attendance.core.Pt
import java.io.ByteArrayOutputStream
import java.nio.FloatBuffer
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlinx.coroutines.suspendCancellableCoroutine

data class DetectedFace(
    /** Five landmarks in template order, or null if ML Kit missed some. */
    val fivePoints: List<Pt>?,
    val eyePoints: List<Pt>?,
    val leftEyeOpenProbability: Float?,
    val rightEyeOpenProbability: Float?,
    val headEulerAngleY: Float,
    val boundingBox: Rect,
)

/**
 * ML Kit face detection (bundled model, offline) with landmarks + contours +
 * classification (eye-open probabilities) enabled. The largest face wins.
 */
class MlKitFaceDetector {
    private val detector = FaceDetection.getClient(
        FaceDetectorOptions.Builder()
            .setPerformanceMode(FaceDetectorOptions.PERFORMANCE_MODE_ACCURATE)
            .setLandmarkMode(FaceDetectorOptions.LANDMARK_MODE_ALL)
            .setContourMode(FaceDetectorOptions.CONTOUR_MODE_ALL)
            .setClassificationMode(FaceDetectorOptions.CLASSIFICATION_MODE_ALL)
            .setMinFaceSize(0.15f)
            .build()
    )

    suspend fun detect(bitmap: Bitmap): DetectedFace? {
        val faces: List<Face> = suspendCancellableCoroutine { cont ->
            detector.process(InputImage.fromBitmap(bitmap, 0))
                .addOnSuccessListener { cont.resume(it) }
                .addOnFailureListener { cont.resumeWithException(it) }
        }
        val face = faces.maxByOrNull { it.boundingBox.width() * it.boundingBox.height() }
            ?: return null
        fun landmark(type: Int): Pt? =
            face.getLandmark(type)?.position?.let { Pt(it.x.toDouble(), it.y.toDouble()) }

        val eyes = listOfNotNull(
            landmark(FaceLandmark.LEFT_EYE), landmark(FaceLandmark.RIGHT_EYE),
        ).sortedBy { it.x }
        val mouth = listOfNotNull(
            landmark(FaceLandmark.MOUTH_LEFT), landmark(FaceLandmark.MOUTH_RIGHT),
        ).sortedBy { it.x }
        val nose = landmark(FaceLandmark.NOSE_BASE)
        // Template order is image-space (smaller x first), independent of
        // ML Kit's anatomical left/right naming and front-camera mirroring.
        val five = if (eyes.size == 2 && mouth.size == 2 && nose != null) {
            listOf(eyes[0], eyes[1], nose, mouth[0], mouth[1])
        } else null
        return DetectedFace(
            fivePoints = five,
            eyePoints = if (eyes.size == 2) eyes else null,
            leftEyeOpenProbability = face.leftEyeOpenProbability,
            rightEyeOpenProbability = face.rightEyeOpenProbability,
            headEulerAngleY = face.headEulerAngleY,
            boundingBox = face.boundingBox,
        )
    }

    fun close() = detector.close()
}

/**
 * Align a face to the canonical 112x112 SFace template.
 * Primary path: least-squares 5-point similarity transform (rotation +
 * uniform scale + translation) from ML Kit landmarks to [Alignment.TEMPLATE_112].
 * Fallback 1: exact 2-point (eyes) similarity transform.
 * Fallback 2: bounding-box crop + resize (only if eyes are missing).
 */
fun alignFace112(bitmap: Bitmap, face: DetectedFace): Bitmap {
    val out = Bitmap.createBitmap(112, 112, Bitmap.Config.ARGB_8888)
    val canvas = Canvas(out)
    val paint = Paint(Paint.FILTER_BITMAP_FLAG or Paint.ANTI_ALIAS_FLAG)
    val transform = when {
        face.fivePoints != null ->
            Alignment.similarityTransform(face.fivePoints, Alignment.TEMPLATE_112)
        face.eyePoints != null ->
            Alignment.similarityTransform(face.eyePoints, Alignment.TEMPLATE_112.take(2))
        else -> null
    }
    if (transform != null) {
        val m = Matrix()
        m.setValues(
            floatArrayOf(
                transform.a.toFloat(), (-transform.b).toFloat(), transform.tx.toFloat(),
                transform.b.toFloat(), transform.a.toFloat(), transform.ty.toFloat(),
                0f, 0f, 1f,
            )
        )
        canvas.drawBitmap(bitmap, m, paint)
    } else {
        val box = Rect(
            face.boundingBox.left.coerceIn(0, bitmap.width - 1),
            face.boundingBox.top.coerceIn(0, bitmap.height - 1),
            face.boundingBox.right.coerceIn(1, bitmap.width),
            face.boundingBox.bottom.coerceIn(1, bitmap.height),
        )
        canvas.drawBitmap(bitmap, box, Rect(0, 0, 112, 112), paint)
    }
    return out
}

/**
 * SFace embedding extractor (ONNX Runtime Android).
 * Model asset: face_recognition_sface_2021dec.onnx from the OpenCV model zoo
 * (Apache-2.0; see assets/NOTICE_SFace.txt and ANDROID_BUILD_REPORT.md).
 * Input: aligned 112x112, NCHW float, RGB channel order, raw 0-255 values -
 * matching OpenCV FaceRecognizerSF, which builds its blob with swapRB=true
 * and scale 1.0 from a BGR image. Output: 128-d embedding.
 */
class SFaceEmbedder(context: Context) {
    private val env: OrtEnvironment = OrtEnvironment.getEnvironment()
    private val session: OrtSession

    init {
        val bytes = context.assets.open(MODEL_ASSET).use { it.readBytes() }
        val options = OrtSession.SessionOptions().apply { setIntraOpNumThreads(2) }
        session = env.createSession(bytes, options)
    }

    fun embed(aligned112: Bitmap): FloatArray {
        require(aligned112.width == 112 && aligned112.height == 112)
        val pixels = IntArray(112 * 112)
        aligned112.getPixels(pixels, 0, 112, 0, 0, 112, 112)
        val input = FloatArray(3 * 112 * 112)
        val plane = 112 * 112
        for (i in pixels.indices) {
            val p = pixels[i]
            input[i] = ((p shr 16) and 0xFF).toFloat()          // R
            input[plane + i] = ((p shr 8) and 0xFF).toFloat()   // G
            input[2 * plane + i] = (p and 0xFF).toFloat()       // B
        }
        val inputName = session.inputNames.first()
        OnnxTensor.createTensor(
            env, FloatBuffer.wrap(input), longArrayOf(1, 3, 112, 112),
        ).use { tensor ->
            session.run(mapOf(inputName to tensor)).use { result ->
                val value = result[0].value
                @Suppress("UNCHECKED_CAST")
                return when (value) {
                    is Array<*> -> (value[0] as FloatArray).copyOf()
                    is FloatArray -> value.copyOf()
                    else -> throw IllegalStateException(
                        "Unexpected SFace output type: ${value?.javaClass}"
                    )
                }
            }
        }
    }

    fun close() {
        session.close()
    }

    companion object {
        const val MODEL_ASSET = "face_recognition_sface_2021dec.onnx"
    }
}

/** Convert a CameraX YUV_420_888 analysis frame to an upright Bitmap. */
fun ImageProxy.toUprightBitmap(): Bitmap {
    // Respect row/pixel strides: planes are not guaranteed tightly packed.
    val nv21 = ByteArray(width * height * 3 / 2)
    val yPlane = planes[0]
    val yBuffer = yPlane.buffer.duplicate()
    var pos = 0
    for (row in 0 until height) {
        yBuffer.position(row * yPlane.rowStride)
        yBuffer.get(nv21, pos, width)
        pos += width
    }
    val uPlane = planes[1]
    val vPlane = planes[2]
    val uBuffer = uPlane.buffer.duplicate()
    val vBuffer = vPlane.buffer.duplicate()
    for (row in 0 until height / 2) {
        for (col in 0 until width / 2) {
            val vIndex = row * vPlane.rowStride + col * vPlane.pixelStride
            val uIndex = row * uPlane.rowStride + col * uPlane.pixelStride
            nv21[pos++] = vBuffer.get(vIndex)
            nv21[pos++] = uBuffer.get(uIndex)
        }
    }
    val yuv = YuvImage(nv21, ImageFormat.NV21, width, height, null)
    val out = ByteArrayOutputStream()
    yuv.compressToJpeg(Rect(0, 0, width, height), 85, out)
    val bitmap = BitmapFactory.decodeByteArray(out.toByteArray(), 0, out.size())
    val rotation = imageInfo.rotationDegrees
    if (rotation == 0) return bitmap
    val matrix = Matrix().apply { postRotate(rotation.toFloat()) }
    return Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, matrix, true)
}
