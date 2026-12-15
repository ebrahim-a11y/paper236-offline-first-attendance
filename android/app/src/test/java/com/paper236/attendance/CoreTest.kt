package com.paper236.attendance

import com.paper236.attendance.core.Alignment
import com.paper236.attendance.core.AttendanceEventData
import com.paper236.attendance.core.LivenessTracker
import com.paper236.attendance.core.Matching
import com.paper236.attendance.core.Pt
import com.paper236.attendance.core.SyncLogic
import com.paper236.attendance.core.SyncOutcome
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class CoreTest {

    @Test
    fun cosineIdenticalAndOrthogonal() {
        val a = floatArrayOf(1f, 2f, 3f)
        assertEquals(1.0, Matching.cosineSimilarity(a, a), 1e-9)
        assertEquals(
            0.0,
            Matching.cosineSimilarity(floatArrayOf(1f, 0f), floatArrayOf(0f, 1f)),
            1e-9,
        )
        assertEquals(
            -1.0,
            Matching.cosineSimilarity(floatArrayOf(1f, 0f), floatArrayOf(-1f, 0f)),
            1e-9,
        )
        assertEquals(0.0, Matching.cosineSimilarity(floatArrayOf(0f, 0f), a.copyOf(2)), 1e-9)
    }

    @Test
    fun identifyRejectsUnknownBelowThreshold() {
        val gallery = mapOf(
            "EMP-1" to floatArrayOf(1f, 0f, 0f),
            "EMP-2" to floatArrayOf(0f, 1f, 0f),
        )
        val known = Matching.identify(floatArrayOf(0.99f, 0.01f, 0f), gallery)
        assertEquals("EMP-1", known.employeeId)
        assertTrue(known.bestScore >= Matching.COSINE_THRESHOLD)

        // Roughly equidistant / weak match must be rejected as unknown.
        val unknown = Matching.identify(floatArrayOf(0.2f, 0.2f, 0.96f), gallery)
        assertNull(unknown.employeeId)
        assertTrue(unknown.bestScore < Matching.COSINE_THRESHOLD)

        assertEquals(0.363, Matching.COSINE_THRESHOLD, 0.0)
        assertNull(Matching.identify(floatArrayOf(1f, 0f, 0f), emptyMap()).employeeId)
    }

    @Test
    fun embeddingCsvRoundTrip() {
        val emb = FloatArray(128) { it * 0.01f - 0.5f }
        val back = Matching.embeddingFromCsv(Matching.embeddingToCsv(emb))
        assertEquals(128, back.size)
        for (i in emb.indices) assertEquals(emb[i].toDouble(), back[i].toDouble(), 1e-6)
    }

    @Test
    fun alignmentMapsLandmarksOntoTemplate() {
        // Synthetic face: template scaled x3, rotated 10 degrees, translated.
        val theta = Math.toRadians(10.0)
        val scale = 3.0
        val src = Alignment.TEMPLATE_112.map { p ->
            Pt(
                scale * (Math.cos(theta) * p.x - Math.sin(theta) * p.y) + 120.0,
                scale * (Math.sin(theta) * p.x + Math.cos(theta) * p.y) + 80.0,
            )
        }
        val t = Alignment.similarityTransform(src, Alignment.TEMPLATE_112)
        for (i in src.indices) {
            val mapped = t.apply(src[i])
            assertEquals(Alignment.TEMPLATE_112[i].x, mapped.x, 1e-6)
            assertEquals(Alignment.TEMPLATE_112[i].y, mapped.y, 1e-6)
        }
        assertEquals(1.0 / 3.0, t.scale, 1e-9)
    }

    @Test
    fun alignmentEyeOnlyFallback() {
        val eyes = listOf(Pt(100.0, 100.0), Pt(200.0, 100.0))
        val t = Alignment.similarityTransform(eyes, Alignment.TEMPLATE_112.take(2))
        val left = t.apply(eyes[0])
        val right = t.apply(eyes[1])
        assertEquals(Alignment.TEMPLATE_112[0].x, left.x, 1e-6)
        assertEquals(Alignment.TEMPLATE_112[1].x, right.x, 1e-6)
        assertEquals(Alignment.TEMPLATE_112[0].y, left.y, 0.2)
    }

    @Test
    fun livenessChallengeSequence() {
        val tracker = LivenessTracker(timeoutMs = 25_000)
        tracker.start(0)
        // Eyes open -> closed -> open = blink.
        tracker.onFace(100, 0.9f, 0.9f, 0f)
        tracker.onFace(300, 0.1f, 0.1f, 0f)
        tracker.onFace(500, 0.9f, 0.9f, 0f)
        assertEquals(LivenessTracker.Stage.WAIT_TURN_FIRST, tracker.stage)
        // Turn one side, then the other.
        tracker.onFace(800, 0.9f, 0.9f, 25f)
        assertEquals(LivenessTracker.Stage.WAIT_TURN_OTHER, tracker.stage)
        // Same side again must not pass.
        tracker.onFace(1000, 0.9f, 0.9f, 30f)
        assertEquals(LivenessTracker.Stage.WAIT_TURN_OTHER, tracker.stage)
        tracker.onFace(1300, 0.9f, 0.9f, -25f)
        assertEquals(LivenessTracker.Stage.PASSED, tracker.stage)
    }

    @Test
    fun livenessStaticPhotoNeverPassesAndTimesOut() {
        val tracker = LivenessTracker(timeoutMs = 5_000)
        tracker.start(0)
        // A printed photo: eyes always "open", head never turns.
        var t = 0L
        while (t <= 5_250) {
            tracker.onFace(t, 0.95f, 0.95f, 0f)
            t += 250
        }
        assertEquals(LivenessTracker.Stage.FAILED, tracker.stage)
    }

    @Test
    fun payloadMatchesBackendSchemaExactly() {
        val event = AttendanceEventData(
            eventUuid = "11111111-2222-3333-4444-555555555555",
            employeeId = "EMP-001",
            deviceId = "device-abc",
            eventTimestampEpochMs = 1767225600000L,
            attendanceState = "CHECK_IN",
        )
        assertEquals(
            "{\"event_uuid\":\"11111111-2222-3333-4444-555555555555\"," +
                "\"employee_id\":\"EMP-001\",\"device_id\":\"device-abc\"," +
                "\"event_timestamp_epoch_ms\":1767225600000," +
                "\"attendance_state\":\"CHECK_IN\"}",
            event.toJson(),
        )
        val batch = AttendanceEventData.batchJson(listOf(event))
        assertTrue(batch.startsWith("{\"events\":[{"))
        assertTrue(batch.endsWith("}]}"))
        // JSON escaping of hostile ids.
        val weird = event.copy(employeeId = "A\"B\\C")
        assertTrue(weird.toJson().contains("A\\\"B\\\\C"))
    }

    @Test
    fun syncOutcomeMapping() {
        assertEquals(SyncOutcome.SYNCED, SyncLogic.outcomeForStatus(201))
        assertEquals(SyncOutcome.SYNCED, SyncLogic.outcomeForStatus(200)) // duplicate ack
        assertEquals(SyncOutcome.CONFLICT, SyncLogic.outcomeForStatus(409))
        assertEquals(SyncOutcome.RETRY, SyncLogic.outcomeForStatus(500))
        assertEquals(SyncOutcome.RETRY, SyncLogic.outcomeForStatus(422))
        assertEquals(SyncOutcome.RETRY, SyncLogic.outcomeForStatus(-1))
    }
}
