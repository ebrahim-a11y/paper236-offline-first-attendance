package com.paper236.attendance.core

import kotlin.math.sqrt

/**
 * Pure-Kotlin logic (no Android dependencies) so it is unit-testable on the JVM:
 * cosine matching, similarity alignment math, the challenge-response liveness
 * state machine, and the exact backend sync payload.
 */

// ---------------------------------------------------------------- matching

object Matching {
    /**
     * Unknown-rejection threshold on cosine similarity.
     * 0.363 is the OpenCV Zoo / OpenCV tutorial cosine threshold for SFace
     * (LFW row: cosine 0.363, normL2 1.128). It is a starting point from the
     * model's published benchmark, NOT a value validated on any deployment
     * population here; it must be re-validated before operational use.
     */
    const val COSINE_THRESHOLD = 0.363

    fun cosineSimilarity(a: FloatArray, b: FloatArray): Double {
        require(a.size == b.size) { "embedding size mismatch ${a.size} vs ${b.size}" }
        var dot = 0.0
        var na = 0.0
        var nb = 0.0
        for (i in a.indices) {
            dot += a[i].toDouble() * b[i].toDouble()
            na += a[i].toDouble() * a[i].toDouble()
            nb += b[i].toDouble() * b[i].toDouble()
        }
        val denom = sqrt(na) * sqrt(nb)
        return if (denom == 0.0) 0.0 else dot / denom
    }

    data class Identification(val employeeId: String?, val bestScore: Double)

    /** 1:N identification; employeeId is null (unknown) below [threshold]. */
    fun identify(
        probe: FloatArray,
        gallery: Map<String, FloatArray>,
        threshold: Double = COSINE_THRESHOLD,
    ): Identification {
        var bestId: String? = null
        var best = -1.0
        for ((id, emb) in gallery) {
            val s = cosineSimilarity(probe, emb)
            if (s > best) {
                best = s
                bestId = id
            }
        }
        return Identification(if (best >= threshold) bestId else null, best)
    }

    fun embeddingToCsv(emb: FloatArray): String = emb.joinToString(",") { it.toString() }

    fun embeddingFromCsv(csv: String): FloatArray =
        if (csv.isBlank()) FloatArray(0)
        else csv.split(",").map { it.trim().toFloat() }.toFloatArray()
}

// --------------------------------------------------------------- alignment

data class Pt(val x: Double, val y: Double)

/**
 * Similarity transform:  x' = a*x - b*y + tx ;  y' = b*x + a*y + ty
 * (uniform scale + rotation + translation, no reflection, no shear).
 */
data class SimilarityTransform(val a: Double, val b: Double, val tx: Double, val ty: Double) {
    fun apply(p: Pt): Pt = Pt(a * p.x - b * p.y + tx, b * p.x + a * p.y + ty)
    val scale: Double get() = sqrt(a * a + b * b)
}

object Alignment {
    /**
     * Canonical 112x112 five-point template used by ArcFace/SFace-style
     * recognizers (image coordinates, x right, y down):
     * [eye at smaller x, eye at larger x, nose, mouth corner smaller x,
     *  mouth corner larger x].
     */
    val TEMPLATE_112: List<Pt> = listOf(
        Pt(38.2946, 51.6963),
        Pt(73.5318, 51.5014),
        Pt(56.0252, 71.7366),
        Pt(41.5493, 92.3655),
        Pt(70.7299, 92.2041),
    )

    /**
     * Least-squares similarity transform mapping [src] onto [dst]
     * (closed-form Umeyama without reflection). Works for >= 2 point pairs;
     * with 2 pairs (eyes only) it is the exact eye-based similarity.
     */
    fun similarityTransform(src: List<Pt>, dst: List<Pt>): SimilarityTransform {
        require(src.size == dst.size && src.size >= 2) { "need >=2 paired points" }
        val n = src.size.toDouble()
        val msx = src.sumOf { it.x } / n
        val msy = src.sumOf { it.y } / n
        val mdx = dst.sumOf { it.x } / n
        val mdy = dst.sumOf { it.y } / n
        var sxx = 0.0 // sum |src - mean|^2
        var numA = 0.0
        var numB = 0.0
        for (i in src.indices) {
            val sx = src[i].x - msx
            val sy = src[i].y - msy
            val dx = dst[i].x - mdx
            val dy = dst[i].y - mdy
            sxx += sx * sx + sy * sy
            numA += sx * dx + sy * dy
            numB += sx * dy - sy * dx
        }
        require(sxx > 1e-9) { "degenerate landmark set" }
        val a = numA / sxx
        val b = numB / sxx
        val tx = mdx - (a * msx - b * msy)
        val ty = mdy - (b * msx + a * msy)
        return SimilarityTransform(a, b, tx, ty)
    }
}

// ------------------------------------------------- challenge-response liveness

/**
 * Honest challenge-response liveness state machine.
 *
 * This is NOT an LBP/SVM model and NOT a MobileNetV2 model. It asks the user
 * to (1) blink, (2) turn the head to one side, (3) turn it to the other side,
 * observed through ML Kit eye-open probabilities and head Euler angle Y.
 * A printed photo cannot blink or turn; a video replay / mask may still pass.
 * It is a basic presentation-attack deterrent, not a certified PAD system.
 */
class LivenessTracker(
    private val timeoutMs: Long = 25_000,
) {
    enum class Stage { IDLE, WAIT_BLINK_OPEN, WAIT_BLINK_CLOSED, WAIT_BLINK_REOPEN, WAIT_TURN_FIRST, WAIT_TURN_OTHER, PASSED, FAILED }

    var stage: Stage = Stage.IDLE
        private set
    private var startedAtMs: Long = 0
    private var firstTurnSign: Int = 0

    val isActive: Boolean
        get() = stage != Stage.IDLE && stage != Stage.PASSED && stage != Stage.FAILED

    fun start(nowMs: Long) {
        stage = Stage.WAIT_BLINK_OPEN
        startedAtMs = nowMs
        firstTurnSign = 0
    }

    fun reset() {
        stage = Stage.IDLE
        firstTurnSign = 0
    }

    fun prompt(): String = when (stage) {
        Stage.IDLE -> "Liveness: not started"
        Stage.WAIT_BLINK_OPEN, Stage.WAIT_BLINK_CLOSED, Stage.WAIT_BLINK_REOPEN ->
            "Liveness 1/3: look at the camera and blink"
        Stage.WAIT_TURN_FIRST -> "Liveness 2/3: turn your head to one side"
        Stage.WAIT_TURN_OTHER -> "Liveness 3/3: now turn your head to the other side"
        Stage.PASSED -> "Liveness: passed (challenge-response)"
        Stage.FAILED -> "Liveness: failed / timed out - try again"
    }

    /**
     * Feed one detected face. [leftEyeOpen]/[rightEyeOpen] are ML Kit
     * probabilities in [0,1] or null when unavailable; [eulerY] is ML Kit
     * headEulerAngleY in degrees. Returns the new stage.
     */
    fun onFace(nowMs: Long, leftEyeOpen: Float?, rightEyeOpen: Float?, eulerY: Float): Stage {
        if (!isActive) return stage
        if (nowMs - startedAtMs > timeoutMs) {
            stage = Stage.FAILED
            return stage
        }
        val eyesKnown = leftEyeOpen != null && rightEyeOpen != null
        val bothOpen = eyesKnown && leftEyeOpen!! > 0.7f && rightEyeOpen!! > 0.7f
        val bothClosed = eyesKnown && leftEyeOpen!! < 0.3f && rightEyeOpen!! < 0.3f
        when (stage) {
            Stage.WAIT_BLINK_OPEN -> if (bothOpen) stage = Stage.WAIT_BLINK_CLOSED
            Stage.WAIT_BLINK_CLOSED -> if (bothClosed) stage = Stage.WAIT_BLINK_REOPEN
            Stage.WAIT_BLINK_REOPEN -> if (bothOpen) stage = Stage.WAIT_TURN_FIRST
            Stage.WAIT_TURN_FIRST -> {
                if (eulerY > TURN_DEGREES) { firstTurnSign = 1; stage = Stage.WAIT_TURN_OTHER }
                else if (eulerY < -TURN_DEGREES) { firstTurnSign = -1; stage = Stage.WAIT_TURN_OTHER }
            }
            Stage.WAIT_TURN_OTHER -> {
                if ((firstTurnSign == 1 && eulerY < -TURN_DEGREES) ||
                    (firstTurnSign == -1 && eulerY > TURN_DEGREES)
                ) stage = Stage.PASSED
            }
            else -> Unit
        }
        return stage
    }

    companion object {
        const val TURN_DEGREES = 18f
    }
}

// ------------------------------------------------------------------ payload

/** One attendance event, exactly the backend's EventIn schema. */
data class AttendanceEventData(
    val eventUuid: String,
    val employeeId: String,
    val deviceId: String,
    val eventTimestampEpochMs: Long,
    val attendanceState: String, // CHECK_IN or CHECK_OUT
) {
    init {
        require(attendanceState == "CHECK_IN" || attendanceState == "CHECK_OUT") {
            "attendance_state must be CHECK_IN or CHECK_OUT"
        }
        require(eventUuid.isNotBlank() && employeeId.isNotBlank() && deviceId.isNotBlank())
    }

    fun toJson(): String = buildString {
        append("{")
        append("\"event_uuid\":").append(jsonString(eventUuid)).append(",")
        append("\"employee_id\":").append(jsonString(employeeId)).append(",")
        append("\"device_id\":").append(jsonString(deviceId)).append(",")
        append("\"event_timestamp_epoch_ms\":").append(eventTimestampEpochMs).append(",")
        append("\"attendance_state\":").append(jsonString(attendanceState))
        append("}")
    }

    companion object {
        fun batchJson(events: List<AttendanceEventData>): String =
            events.joinToString(prefix = "{\"events\":[", postfix = "]}", separator = ",") { it.toJson() }

        fun jsonString(s: String): String = buildString {
            append('"')
            for (c in s) {
                when (c) {
                    '"' -> append("\\\"")
                    '\\' -> append("\\\\")
                    '\n' -> append("\\n")
                    '\r' -> append("\\r")
                    '\t' -> append("\\t")
                    else -> if (c.code < 0x20) append("\\u%04x".format(c.code)) else append(c)
                }
            }
            append('"')
        }
    }
}

enum class SyncOutcome { SYNCED, CONFLICT, RETRY }

object SyncLogic {
    /**
     * Backend contract (backend/app.py):
     * 201 stored new, 200 stored duplicate (identical payload) -> synced;
     * 409 same UUID different payload, original preserved -> conflict (do not
     * retry blindly; surface it); anything else -> retry later.
     */
    fun outcomeForStatus(statusCode: Int): SyncOutcome = when (statusCode) {
        200, 201 -> SyncOutcome.SYNCED
        409 -> SyncOutcome.CONFLICT
        else -> SyncOutcome.RETRY
    }
}
