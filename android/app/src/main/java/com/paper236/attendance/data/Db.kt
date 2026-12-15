package com.paper236.attendance.data

import android.content.Context
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.PrimaryKey
import androidx.room.Query
import androidx.room.Room
import androidx.room.RoomDatabase
import androidx.room.Update

/** One enrolled employee: a single 128-d SFace embedding (CSV) stored locally. */
@Entity(tableName = "enrollments")
data class Enrollment(
    @PrimaryKey val employeeId: String,
    val embeddingCsv: String,
    val createdAtEpochMs: Long,
)

/**
 * Offline attendance queue row. status: PENDING -> SYNCED (backend ack
 * 201/200) or CONFLICT (backend 409, kept for inspection, not auto-retried).
 */
@Entity(tableName = "attendance_queue")
data class QueueEvent(
    @PrimaryKey val eventUuid: String,
    val employeeId: String,
    val deviceId: String,
    val eventTimestampEpochMs: Long,
    val attendanceState: String,
    val status: String = STATUS_PENDING,
    val attempts: Int = 0,
    val lastError: String? = null,
) {
    companion object {
        const val STATUS_PENDING = "PENDING"
        const val STATUS_SYNCED = "SYNCED"
        const val STATUS_CONFLICT = "CONFLICT"
    }
}

@Dao
interface EnrollmentDao {
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(enrollment: Enrollment)

    @Query("SELECT * FROM enrollments")
    suspend fun all(): List<Enrollment>

    @Query("SELECT * FROM enrollments WHERE employeeId = :id")
    suspend fun byId(id: String): Enrollment?

    @Query("SELECT COUNT(*) FROM enrollments")
    suspend fun count(): Int
}

@Dao
interface QueueDao {
    @Insert(onConflict = OnConflictStrategy.ABORT)
    suspend fun insert(event: QueueEvent)

    @Update
    suspend fun update(event: QueueEvent)

    @Query("SELECT * FROM attendance_queue WHERE status = 'PENDING' ORDER BY eventTimestampEpochMs ASC")
    suspend fun pending(): List<QueueEvent>

    @Query("SELECT COUNT(*) FROM attendance_queue WHERE status = 'PENDING'")
    suspend fun pendingCount(): Int

    @Query("SELECT COUNT(*) FROM attendance_queue WHERE status = 'CONFLICT'")
    suspend fun conflictCount(): Int

    @Query("SELECT COUNT(*) FROM attendance_queue WHERE status = 'SYNCED'")
    suspend fun syncedCount(): Int
}

@Database(entities = [Enrollment::class, QueueEvent::class], version = 1, exportSchema = false)
abstract class AttendanceDatabase : RoomDatabase() {
    abstract fun enrollmentDao(): EnrollmentDao
    abstract fun queueDao(): QueueDao

    companion object {
        @Volatile
        private var instance: AttendanceDatabase? = null

        fun get(context: Context): AttendanceDatabase =
            instance ?: synchronized(this) {
                instance ?: Room.databaseBuilder(
                    context.applicationContext,
                    AttendanceDatabase::class.java,
                    "paper236-attendance.db",
                ).build().also { instance = it }
            }
    }
}
