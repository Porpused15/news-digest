package io.github.porpused15.editions

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.time.Duration
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime

// Morning notification. Once a day at CHECK_TIME the worker looks for today's date in
// each followed country's index.json. Once it's in all of them, it posts one notification with the reader's own
// edition (local headlines first). If not, it checks again every RETRY_MIN minutes until
// LAST_HOUR, then waits for tomorrow. Nothing is posted if the app already showed today's
// edition, no edition is chosen, or the switch in Settings is off.

object MorningCheck {
    val CHECK_TIME: LocalTime = LocalTime.of(6, 40)
    const val RETRY_MIN = 30L
    const val LAST_HOUR = 12
    private const val WORK = "morning-check"

    fun nextMorning(now: LocalDateTime): LocalDateTime {
        val today = now.toLocalDate().atTime(CHECK_TIME)
        return if (today.isAfter(now)) today else today.plusDays(1)
    }

    fun inWindow(now: LocalDateTime): Boolean =
        !now.toLocalTime().isBefore(CHECK_TIME) && now.hour < LAST_HOUR

    /** Inside the window, wait 2 minutes so an app that was just opened has marked today's
     *  edition as seen (no alert about what's on screen). */
    fun firstRun(now: LocalDateTime, doneToday: Boolean): LocalDateTime =
        if (inWindow(now) && !doneToday) now.plusMinutes(2) else nextMorning(now)

    fun afterMiss(now: LocalDateTime): LocalDateTime {
        val retry = now.plusMinutes(RETRY_MIN)
        return if (retry.toLocalDate() == now.toLocalDate() && retry.hour < LAST_HOUR) retry
        else nextMorning(now)
    }

    fun arm(context: Context) {
        val prefs = Prefs(context)
        val wm = WorkManager.getInstance(context)
        if (!prefs.notifyOn) { wm.cancelUniqueWork(WORK); return }
        val now = LocalDateTime.now()
        enqueue(context, firstRun(now, prefs.notified == LocalDate.now().toString()), ExistingWorkPolicy.REPLACE)
    }

    internal fun next(context: Context, at: LocalDateTime) =
        enqueue(context, at, ExistingWorkPolicy.APPEND_OR_REPLACE)

    private fun enqueue(context: Context, at: LocalDateTime, policy: ExistingWorkPolicy) {
        val delay = Duration.between(LocalDateTime.now(), at).coerceAtLeast(Duration.ZERO)
        val req = OneTimeWorkRequestBuilder<CheckWorker>()
            .setInitialDelay(delay)
            .setConstraints(Constraints(requiredNetworkType = NetworkType.CONNECTED))
            .build()
        WorkManager.getInstance(context).enqueueUniqueWork(WORK, policy, req)
    }
}

class CheckWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {

    override suspend fun doWork(): Result {
        val ctx = applicationContext
        Net.init(ctx)
        val prefs = Prefs(ctx)
        val now = LocalDateTime.now()
        val today = now.toLocalDate().toString()
        val followed = prefs.followed
        if (!prefs.notifyOn || followed == null) return Result.success()
        if (prefs.notified == today) {
            MorningCheck.next(ctx, MorningCheck.nextMorning(now))
            return Result.success()
        }
        // Wait until every followed country has published today (they publish one after the
        // other); on the morning's last try, notify about whichever has.
        // A saved list means no connection: same as not out yet.
        val countries = followed.map { it.country }.distinct()
        val out = countries.filter { c ->
            runCatching { Net.index(c) }.getOrNull()?.takeIf { !it.second }?.first?.dates?.contains(today) == true
        }
        val lastTry = MorningCheck.afterMiss(now) == MorningCheck.nextMorning(now)
        if (out.isEmpty() || (out.size < countries.size && !lastTry)) {
            MorningCheck.next(ctx, MorningCheck.afterMiss(now))  // not out yet, or offline
            return Result.success()
        }
        val edition = runCatching {
            val regions = countries.mapNotNull { c -> runCatching { c to Net.regions(c) }.getOrNull() }.toMap()
            Net.edition(today, levelsFor(followed, regions), prefs.language)
        }.getOrNull()
        notify(ctx, edition)
        prefs.notified = today
        MorningCheck.next(ctx, MorningCheck.nextMorning(now))
        return Result.success()
    }

    companion object {
        private const val CHANNEL = "edition"

        fun notify(ctx: Context, e: Edition?) {
            if (Build.VERSION.SDK_INT >= 33 && ContextCompat.checkSelfPermission(
                    ctx, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return
            val nm = ctx.getSystemService(NotificationManager::class.java)
            nm.createNotificationChannel(
                NotificationChannel(CHANNEL, "Morning edition", NotificationManager.IMPORTANCE_DEFAULT))

            val n = e?.storyCount ?: 0
            val title = if (e == null) "Today's edition is ready"
                        else "Today's edition: $n ${if (n == 1) "story" else "stories"}"
            val top = e?.headlinesLocalFirst?.take(4)?.map { "• $it" }.orEmpty()
            val open = PendingIntent.getActivity(
                ctx, 0,
                Intent(ctx, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
            val notification = NotificationCompat.Builder(ctx, CHANNEL)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(title)
                .setContentText(top.firstOrNull()?.removePrefix("• ") ?: "Tap to read")
                .setStyle(NotificationCompat.BigTextStyle().bigText(top.joinToString("\n")))
                .setContentIntent(open)
                .setAutoCancel(true)
                .build()
            @Suppress("MissingPermission")  // checked above
            NotificationManagerCompat.from(ctx).notify(1, notification)
        }
    }
}
