package com.paper236.attendance.ui

import android.Manifest
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.os.Bundle
import android.text.InputType
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.activity.ComponentActivity
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import com.paper236.attendance.core.LivenessTracker
import com.paper236.attendance.core.Matching
import com.paper236.attendance.data.AttendanceDatabase
import com.paper236.attendance.data.Enrollment
import com.paper236.attendance.data.QueueEvent
import com.paper236.attendance.face.DetectedFace
import com.paper236.attendance.face.MlKitFaceDetector
import com.paper236.attendance.face.SFaceEmbedder
import com.paper236.attendance.face.alignFace112
import com.paper236.attendance.face.toUprightBitmap
import com.paper236.attendance.sync.Prefs
import com.paper236.attendance.sync.SyncEngine
import com.paper236.attendance.sync.SyncWorker
import java.util.UUID
import java.util.concurrent.Executors
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * Paper 236 offline-first attendance - debug build.
 *
 * Flow: CameraX preview + analysis -> ML Kit face/landmarks -> 5-point
 * similarity alignment to 112x112 -> SFace ONNX embedding -> cosine matching
 * (threshold 0.363) -> Room offline queue -> WorkManager/manual sync to the
 * FastAPI backend. Liveness is an honest ML Kit challenge-response check
 * (blink + head turns); it is NOT LBP/SVM and NOT MobileNetV2.
 */
class MainActivity : ComponentActivity() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private val analyzerExecutor = Executors.newSingleThreadExecutor()
    private val detector = MlKitFaceDetector()
    private val liveness = LivenessTracker()

    @Volatile private var embedder: SFaceEmbedder? = null
    @Volatile private var latestBitmap: Bitmap? = null
    @Volatile private var latestFace: DetectedFace? = null
    @Volatile private var latestFrameAtMs: Long = 0
    @Volatile private var analyzing = false
    private var pendingAttendanceState: String? = null

    private lateinit var previewView: PreviewView
    private lateinit var employeeIdInput: EditText
    private lateinit var backendUrlInput: EditText
    private lateinit var statusText: TextView
    private lateinit var queueText: TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        buildUi()
        backendUrlInput.setText(Prefs.backendUrl(this))
        setStatus(
            "Ready. Device ID ${Prefs.deviceId(this).take(8)}... " +
                "Enter employee ID, Enroll once, then Check-in. " +
                "Set backend URL to your PC's LAN IP (same Wi-Fi)."
        )
        refreshCounts()
        SyncWorker.enqueue(this)
        if (hasCameraPermission()) startCamera()
        else ActivityCompat.requestPermissions(
            this, arrayOf(Manifest.permission.CAMERA), REQ_CAMERA,
        )
    }

    override fun onRequestPermissionsResult(
        requestCode: Int, permissions: Array<String>, grantResults: IntArray,
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == REQ_CAMERA) {
            if (grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED) startCamera()
            else setStatus("Camera permission denied. Grant it in Settings to enroll/check in.")
        }
    }

    override fun onPause() {
        super.onPause()
        if (::backendUrlInput.isInitialized) {
            Prefs.setBackendUrl(this, backendUrlInput.text.toString())
        }
    }

    override fun onDestroy() {
        scope.cancel()
        analyzerExecutor.shutdown()
        detector.close()
        embedder?.close()
        super.onDestroy()
    }

    // ------------------------------------------------------------------ UI

    private fun buildUi() {
        val pad = (16 * resources.displayMetrics.density).toInt()
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad, pad, pad, pad)
        }
        fun label(text: String) = TextView(this).apply {
            this.text = text
            textSize = 15f
        }
        fun input(hint: String, type: Int = InputType.TYPE_CLASS_TEXT) = EditText(this).apply {
            this.hint = hint
            inputType = type
            layoutParams = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT,
            )
        }
        fun button(text: String, onClick: () -> Unit) = Button(this).apply {
            this.text = text
            layoutParams = LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f,
            )
            setOnClickListener { onClick() }
        }
        fun row(vararg buttons: Button) = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            buttons.forEach { addView(it) }
        }

        root.addView(label("Paper 236 Attendance (debug)"))
        previewView = PreviewView(this).apply {
            layoutParams = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                (380 * resources.displayMetrics.density).toInt(),
            )
            scaleType = PreviewView.ScaleType.FILL_CENTER
        }
        root.addView(previewView)

        root.addView(label("Employee ID (blank at check-in = identify 1:N)"))
        employeeIdInput = input("e.g. EMP-001")
        root.addView(employeeIdInput)

        root.addView(label("Backend URL (PC LAN IP, same Wi-Fi; cleartext = local testing only)"))
        backendUrlInput = input(
            Prefs.DEFAULT_BACKEND_URL,
            InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI,
        )
        root.addView(backendUrlInput)

        root.addView(row(
            button("Enroll") { onEnroll() },
            button("Check-in") { onAttendance("CHECK_IN") },
            button("Check-out") { onAttendance("CHECK_OUT") },
        ))
        root.addView(row(
            button("Sync now") { onSyncNow() },
            button("Save URL") {
                Prefs.setBackendUrl(this, backendUrlInput.text.toString())
                setStatus("Backend URL saved: ${Prefs.backendUrl(this)}")
            },
        ))

        queueText = label("Queue: ...")
        root.addView(queueText)
        statusText = label("")
        root.addView(statusText)
        root.addView(label(
            "Liveness = ML Kit challenge-response (blink + head turns), " +
                "not LBP/SVM, not MobileNetV2. Matching: SFace cosine, " +
                "threshold ${Matching.COSINE_THRESHOLD}."
        ))
        setContentView(ScrollView(this).apply { addView(root) })
    }

    private fun setStatus(msg: String) {
        runOnUiThread { if (::statusText.isInitialized) statusText.text = msg }
    }

    private fun refreshCounts() {
        scope.launch {
            val db = AttendanceDatabase.get(this@MainActivity)
            val enrolled = withContext(Dispatchers.IO) { db.enrollmentDao().count() }
            val pending = withContext(Dispatchers.IO) { db.queueDao().pendingCount() }
            val synced = withContext(Dispatchers.IO) { db.queueDao().syncedCount() }
            val conflicts = withContext(Dispatchers.IO) { db.queueDao().conflictCount() }
            queueText.text =
                "Enrolled: $enrolled   Queue pending: $pending   Synced: $synced   Conflicts: $conflicts"
        }
    }

    // --------------------------------------------------------------- camera

    private fun hasCameraPermission(): Boolean =
        ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) ==
            PackageManager.PERMISSION_GRANTED

    private fun startCamera() {
        val future = ProcessCameraProvider.getInstance(this)
        future.addListener({
            val provider = future.get()
            val preview = Preview.Builder().build().also {
                it.setSurfaceProvider(previewView.surfaceProvider)
            }
            val analysis = ImageAnalysis.Builder()
                .setTargetResolution(android.util.Size(1280, 720))
                .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                .build()
            analysis.setAnalyzer(analyzerExecutor) { image ->
                val now = System.currentTimeMillis()
                if (analyzing || now - latestFrameAtMs < 200) {
                    image.close()
                    return@setAnalyzer
                }
                analyzing = true
                try {
                    val bitmap = image.toUprightBitmap()
                    scope.launch(Dispatchers.Default) {
                        try {
                            val face = detector.detect(bitmap)
                            latestBitmap = bitmap
                            latestFace = face
                            latestFrameAtMs = System.currentTimeMillis()
                            withContext(Dispatchers.Main) { onFaceFrame(face) }
                        } catch (e: Exception) {
                            setStatus("Face detection error: ${e.message}")
                        } finally {
                            analyzing = false
                        }
                    }
                } catch (e: Exception) {
                    analyzing = false
                    setStatus("Camera frame error: ${e.message}")
                } finally {
                    image.close()
                }
            }
            val selector = try {
                CameraSelector.DEFAULT_FRONT_CAMERA
            } catch (e: Exception) {
                CameraSelector.DEFAULT_BACK_CAMERA
            }
            try {
                provider.unbindAll()
                provider.bindToLifecycle(this, selector, preview, analysis)
            } catch (e: Exception) {
                // Front camera unavailable (some emulators/tablets): try back.
                try {
                    provider.unbindAll()
                    provider.bindToLifecycle(
                        this, CameraSelector.DEFAULT_BACK_CAMERA, preview, analysis,
                    )
                } catch (e2: Exception) {
                    setStatus("Camera start failed: ${e2.message}")
                }
            }
        }, ContextCompat.getMainExecutor(this))
    }

    private fun onFaceFrame(face: DetectedFace?) {
        if (!liveness.isActive) return
        if (face == null) {
            setStatus(liveness.prompt() + " (no face seen)")
            return
        }
        val stage = liveness.onFace(
            System.currentTimeMillis(),
            face.leftEyeOpenProbability, face.rightEyeOpenProbability,
            face.headEulerAngleY,
        )
        when (stage) {
            LivenessTracker.Stage.PASSED -> {
                val state = pendingAttendanceState
                pendingAttendanceState = null
                liveness.reset()
                if (state != null) matchAndQueue(state)
            }
            LivenessTracker.Stage.FAILED -> {
                pendingAttendanceState = null
                setStatus("Liveness failed/timed out. No attendance recorded. Try Check-in again.")
                liveness.reset()
            }
            else -> setStatus(liveness.prompt())
        }
    }

    // -------------------------------------------------------------- actions

    private fun freshFaceOrWarn(): Pair<Bitmap, DetectedFace>? {
        if (!hasCameraPermission()) {
            ActivityCompat.requestPermissions(
                this, arrayOf(Manifest.permission.CAMERA), REQ_CAMERA,
            )
            setStatus("Camera permission needed first.")
            return null
        }
        val bitmap = latestBitmap
        val face = latestFace
        if (bitmap == null || face == null ||
            System.currentTimeMillis() - latestFrameAtMs > 3000
        ) {
            setStatus("No face detected yet. Face the camera in good light and retry.")
            return null
        }
        return bitmap to face
    }

    private suspend fun embedderOrLoad(): SFaceEmbedder =
        embedder ?: withContext(Dispatchers.IO) {
            synchronized(this@MainActivity) {
                embedder ?: SFaceEmbedder(applicationContext).also { embedder = it }
            }
        }

    private fun onEnroll() {
        val employeeId = employeeIdInput.text.toString().trim()
        if (employeeId.isBlank()) {
            setStatus("Enter an employee ID before Enroll.")
            return
        }
        val (bitmap, face) = freshFaceOrWarn() ?: return
        setStatus("Enrolling $employeeId ...")
        scope.launch {
            try {
                val embedding = withContext(Dispatchers.Default) {
                    embedderOrLoad().embed(alignFace112(bitmap, face))
                }
                withContext(Dispatchers.IO) {
                    AttendanceDatabase.get(this@MainActivity).enrollmentDao().upsert(
                        Enrollment(
                            employeeId,
                            Matching.embeddingToCsv(embedding),
                            System.currentTimeMillis(),
                        )
                    )
                }
                setStatus(
                    "Enrolled $employeeId (${embedding.size}-d SFace embedding stored locally). " +
                        "Now use Check-in."
                )
                refreshCounts()
            } catch (e: Exception) {
                setStatus("Enroll failed: ${e.message}")
            }
        }
    }

    private fun onAttendance(state: String) {
        if (freshFaceOrWarn() == null) return
        pendingAttendanceState = state
        liveness.start(System.currentTimeMillis())
        setStatus(liveness.prompt())
    }

    private fun matchAndQueue(state: String) {
        val (bitmap, face) = freshFaceOrWarn() ?: return
        val enteredId = employeeIdInput.text.toString().trim()
        setStatus("Liveness passed. Matching face ...")
        scope.launch {
            try {
                val probe = withContext(Dispatchers.Default) {
                    embedderOrLoad().embed(alignFace112(bitmap, face))
                }
                val db = AttendanceDatabase.get(this@MainActivity)
                val enrollments = withContext(Dispatchers.IO) { db.enrollmentDao().all() }
                if (enrollments.isEmpty()) {
                    setStatus("Nobody enrolled yet. Enroll first.")
                    return@launch
                }
                val gallery = enrollments.associate {
                    it.employeeId to Matching.embeddingFromCsv(it.embeddingCsv)
                }
                val (matchedId, score) = if (enteredId.isNotBlank()) {
                    val enrolled = gallery[enteredId]
                    if (enrolled == null) {
                        setStatus("Employee $enteredId is not enrolled on this phone.")
                        return@launch
                    }
                    val s = Matching.cosineSimilarity(probe, enrolled)
                    (if (s >= Matching.COSINE_THRESHOLD) enteredId else null) to s
                } else {
                    val id = Matching.identify(probe, gallery)
                    id.employeeId to id.bestScore
                }
                if (matchedId == null) {
                    setStatus(
                        "Unknown / rejected: best cosine %.3f < threshold %.3f. ".format(
                            score, Matching.COSINE_THRESHOLD,
                        ) + "No attendance recorded."
                    )
                    return@launch
                }
                val event = QueueEvent(
                    eventUuid = UUID.randomUUID().toString(),
                    employeeId = matchedId,
                    deviceId = Prefs.deviceId(this@MainActivity),
                    eventTimestampEpochMs = System.currentTimeMillis(),
                    attendanceState = state,
                )
                withContext(Dispatchers.IO) { db.queueDao().insert(event) }
                SyncWorker.enqueue(this@MainActivity)
                setStatus(
                    "$state recorded for $matchedId (cosine %.3f). ".format(score) +
                        "Queued offline; will sync when backend is reachable."
                )
                refreshCounts()
            } catch (e: Exception) {
                setStatus("Check-in failed: ${e.message}")
            }
        }
    }

    private fun onSyncNow() {
        Prefs.setBackendUrl(this, backendUrlInput.text.toString())
        val url = Prefs.backendUrl(this)
        setStatus("Syncing to $url ...")
        scope.launch {
            val report = SyncEngine.syncNow(this@MainActivity, url)
            setStatus(report.message)
            refreshCounts()
        }
    }

    companion object {
        private const val REQ_CAMERA = 1001
    }
}
