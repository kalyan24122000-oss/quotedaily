package com.quotedaily.app.notifications

import android.content.Context
import androidx.work.*
import com.quotedaily.app.QuoteDailyApp
import java.time.Duration
import java.time.LocalTime
import java.time.ZoneId
import java.time.ZonedDateTime
import java.util.concurrent.TimeUnit

class DailyReminderWorker(
  appContext: Context,
  params: WorkerParameters,
) : CoroutineWorker(appContext, params) {
  override suspend fun doWork(): Result {
    val app = applicationContext as? QuoteDailyApp ?: return Result.success()
    val session = app.repository.currentSession()
    if (session.token.isNotBlank() && session.dailyReminderEnabled) {
      NotificationHelper.showNotification(
        context = applicationContext,
        title = "Today's 5 Daily Quotes Are Ready",
        body = "Open QuoteDaily to read today's shared daily quotation collection.",
      )
      NotificationScheduler.scheduleDailyReminder(
        context = applicationContext,
        preferredTimeIst = session.preferredTimeIst,
        enabled = true,
      )
    }
    return Result.success()
  }
}

class AnnouncementSyncWorker(
  appContext: Context,
  params: WorkerParameters,
) : CoroutineWorker(appContext, params) {
  override suspend fun doWork(): Result {
    val app = applicationContext as? QuoteDailyApp ?: return Result.success()
    val session = app.repository.currentSession()
    if (session.token.isBlank()) {
      return Result.success()
    }

    val historyResult = app.repository.getNotificationHistory()
    val items = historyResult.getOrElse { return Result.retry() }
    if (items.isEmpty()) {
      return Result.success()
    }

    val newestId = items.first().id
    val lastSeen = session.lastSeenNotificationId
    if (lastSeen.isBlank()) {
      // First sync after login: mark current feed seen without spamming old history
      app.repository.saveLastSeenNotificationId(newestId)
      return Result.success()
    }

    if (newestId != lastSeen) {
      val unseen = items.takeWhile { it.id != lastSeen }
      unseen.asReversed().forEach { item ->
        val allowed = when (item.notificationType) {
          "daily_digest" -> session.dailyReminderEnabled
          else -> session.announcementsEnabled
        }
        if (allowed) {
          NotificationHelper.showNotification(
            context = applicationContext,
            title = item.title,
            body = item.body,
          )
        }
      }
      app.repository.saveLastSeenNotificationId(newestId)
    }

    return Result.success()
  }
}

object NotificationScheduler {
  private const val DAILY_WORK_NAME = "quotedaily_daily_reminder"
  private const val SYNC_WORK_NAME = "quotedaily_announcement_sync"

  fun scheduleDailyReminder(context: Context, preferredTimeIst: String, enabled: Boolean) {
    val wm = WorkManager.getInstance(context)
    if (!enabled) {
      wm.cancelUniqueWork(DAILY_WORK_NAME)
      return
    }

    val delayMillis = computeDelayUntilNextIst(preferredTimeIst)
    val request = OneTimeWorkRequestBuilder<DailyReminderWorker>()
      .setInitialDelay(delayMillis, TimeUnit.MILLISECONDS)
      .build()

    wm.enqueueUniqueWork(DAILY_WORK_NAME, ExistingWorkPolicy.REPLACE, request)
  }

  fun scheduleAnnouncementSync(context: Context, enabled: Boolean) {
    val wm = WorkManager.getInstance(context)
    if (!enabled) {
      wm.cancelUniqueWork(SYNC_WORK_NAME)
      return
    }

    val constraints = Constraints.Builder()
      .setRequiredNetworkType(NetworkType.CONNECTED)
      .build()

    val request = PeriodicWorkRequestBuilder<AnnouncementSyncWorker>(15, TimeUnit.MINUTES)
      .setConstraints(constraints)
      .build()

    wm.enqueueUniquePeriodicWork(
      SYNC_WORK_NAME,
      ExistingPeriodicWorkPolicy.UPDATE,
      request,
    )
  }

  fun cancelAll(context: Context) {
    val wm = WorkManager.getInstance(context)
    wm.cancelUniqueWork(DAILY_WORK_NAME)
    wm.cancelUniqueWork(SYNC_WORK_NAME)
  }

  internal fun computeDelayUntilNextIst(timeStr: String): Long {
    val ist = ZoneId.of("Asia/Kolkata")
    val targetTime = runCatching { LocalTime.parse(timeStr.trim()) }.getOrDefault(LocalTime.of(8, 0))
    val now = ZonedDateTime.now(ist)
    var next = now.withHour(targetTime.hour).withMinute(targetTime.minute).withSecond(0).withNano(0)
    if (!next.isAfter(now)) {
      next = next.plusDays(1)
    }
    return Duration.between(now, next).toMillis().coerceAtLeast(1000L)
  }
}
