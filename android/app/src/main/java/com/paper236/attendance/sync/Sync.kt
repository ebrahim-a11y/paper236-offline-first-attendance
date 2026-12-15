package com.paper236.attendance.sync

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import androidx.work.workDataOf
import com.paper236.attendance.core.AttendanceEventData
import com.paper236.attendance.core.SyncLogic
import com.paper236.attendance.core.SyncOutcome
import com.paper236.attendance.data.AttendanceDatabase
import com.paper236.attendance.data.QueueEvent
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject

object Prefs {
    private const val NAME = "paper236_prefs"
    const val KEY_BACKEND_URL = "backend_url"
    const val KEY_DEVICE_ID = "device_id"

    /** Placeholder LAN example only - the user must set their PC's LAN IP. */
    const val DEFAULT_BACKEND_URL = "http://192.168.1.100:8000"

    fun backendUrl(context: Context): String =
        context.getSharedPreferences(NAME, Context.MODE_PRIVATE)
            .getString(KEY_BACKEND_URL, DEFAULT_BACKEND_URL) ?: DEFAULT_BACKEND_URL

    fun setBackendUrl(context: Context, url: String) {
        context.getSharedPreferences(NAME, Context.MODE_PRIVATE)
            .edit().putString(KEY_BACKEND_URL, url.trim().trimEnd('/')).apply()
    }

    /** Stable per-install device UUID, generated once and persisted. */
    fun deviceId(context: Context): String {
        val prefs = context.getSharedPreferences(NAME, Context.MODE_PRIVATE)
        prefs.getString(KEY_DEVICE_ID, null)?.let { return it }
        val id = java.util.UUID.randomUUID().toString()
        prefs.edit().putString(KEY_DEVICE_ID, id).apply()
        return id
    }
}

data class SyncReport(
    val attempted: Int,
    val synced: Int,
    val conflicts: Int,
    val stillPending: Int,
    val message: String,
)

object SyncEngine {
    private val client = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(20, TimeUnit.SECONDS)
        .build()

    /**
     * POST all PENDING queue rows to {baseUrl}/events/batch with the exact
     * backend payload {"events":[{event_uuid, employee_id, device_id,
     * event_timestamp_epoch_ms, attendance_state}, ...]}.
     * Per-event status_code in the response decides SYNCED (201/200),
     * CONFLICT (409) or stay PENDING (anything else / network failure).
     */
    suspend fun syncNow(context: Context, baseUrl: String): SyncReport =
        withContext(Dispatchers.IO) {
            val db = AttendanceDatabase.get(context)
            val pending = db.queueDao().pending()
            if (pending.isEmpty()) {
                return@withContext SyncReport(0, 0, 0, 0, "Queue empty - nothing to sync.")
            }
            val events = pending.map {
                AttendanceEventData(
                    it.eventUuid, it.employeeId, it.deviceId,
                    it.eventTimestampEpochMs, it.attendanceState,
                )
            }
            val url = baseUrl.trim().trimEnd('/') + "/events/batch"
            val body = AttendanceEventData.batchJson(events)
                .toRequestBody("application/json; charset=utf-8".toMediaType())
            val request = Request.Builder().url(url).post(body).build()
            try {
                client.newCall(request).execute().use { response ->
                    val text = response.body?.string().orEmpty()
                    if (!response.isSuccessful) {
                        markAttempts(db, pending, "HTTP ${response.code}: ${text.take(200)}")
                        return@withContext SyncReport(
                            pending.size, 0, 0, pending.size,
                            "Sync failed: HTTP ${response.code} from $url. Events stay queued.",
                        )
                    }
                    val results = JSONObject(text).optJSONArray("results")
                    if (results == null || results.length() != pending.size) {
                        markAttempts(db, pending, "Unexpected response: ${text.take(200)}")
                        return@withContext SyncReport(
                            pending.size, 0, 0, pending.size,
                            "Sync failed: unexpected backend response. Events stay queued.",
                        )
                    }
                    var synced = 0
                    var conflicts = 0
                    var still = 0
                    for (i in pending.indices) {
                        val row = pending[i]
                        val code = results.getJSONObject(i).optInt("status_code", -1)
                        when (SyncLogic.outcomeForStatus(code)) {
                            SyncOutcome.SYNCED -> {
                                db.queueDao().update(
                                    row.copy(
                                        status = QueueEvent.STATUS_SYNCED,
                                        attempts = row.attempts + 1, lastError = null,
                                    )
                                )
                                synced++
                            }
                            SyncOutcome.CONFLICT -> {
                                db.queueDao().update(
                                    row.copy(
                                        status = QueueEvent.STATUS_CONFLICT,
                                        attempts = row.attempts + 1,
                                        lastError = "Backend 409: UUID exists with different payload; original preserved.",
                                    )
                                )
                                conflicts++
                            }
                            SyncOutcome.RETRY -> {
                                db.queueDao().update(
                                    row.copy(
                                        attempts = row.attempts + 1,
                                        lastError = "Backend status $code",
                                    )
                                )
                                still++
                            }
                        }
                    }
                    SyncReport(
                        pending.size, synced, conflicts, still,
                        "Sync done: $synced synced, $conflicts conflict(s), $still still pending.",
                    )
                }
            } catch (e: Exception) {
                markAttempts(db, pending, e.message ?: e.javaClass.simpleName)
                SyncReport(
                    pending.size, 0, 0, pending.size,
                    "Sync failed (${e.message ?: e.javaClass.simpleName}). " +
                        "Check backend URL / same Wi-Fi. Events stay queued.",
                )
            }
        }

    private suspend fun markAttempts(
        db: AttendanceDatabase,
        rows: List<QueueEvent>,
        error: String,
    ) {
        for (row in rows) {
            db.queueDao().update(row.copy(attempts = row.attempts + 1, lastError = error))
        }
    }
}

/** Background sync; also enqueued after every check-in and on app start. */
class SyncWorker(context: Context, params: WorkerParameters) :
    CoroutineWorker(context, params) {

    override suspend fun doWork(): Result {
        val url = inputData.getString(Prefs.KEY_BACKEND_URL)
            ?: Prefs.backendUrl(applicationContext)
        val report = SyncEngine.syncNow(applicationContext, url)
        // Retry with backoff only if events remain pending due to failure.
        return if (report.stillPending > 0 && report.attempted > 0) Result.retry()
        else Result.success()
    }

    companion object {
        fun enqueue(context: Context) {
            val request = OneTimeWorkRequestBuilder<SyncWorker>()
                .setConstraints(
                    Constraints.Builder()
                        .setRequiredNetworkType(NetworkType.CONNECTED)
                        .build()
                )
                .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
                .setInputData(workDataOf(Prefs.KEY_BACKEND_URL to Prefs.backendUrl(context)))
                .build()
            WorkManager.getInstance(context).enqueueUniqueWork(
                "paper236-sync", ExistingWorkPolicy.REPLACE, request,
            )
        }
    }
}
