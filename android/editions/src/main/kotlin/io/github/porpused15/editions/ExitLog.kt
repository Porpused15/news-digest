package io.github.porpused15.editions

import android.app.ActivityManager
import android.app.ApplicationExitInfo
import android.content.Context
import android.os.Build
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * Diagnostics: Android's own record of why this app's process last ended (ApplicationExitInfo,
 * Android 11+). Shown in Settings → About so a disappearing app can be traced without adb.
 * Null below Android 11 or if the system has no records.
 */
/**
 * Writes the stack trace of an uncaught exception to a file before the app dies, then hands the
 * exception on to Android as usual. ApplicationExitInfo records only "crash", not the exception.
 */
fun recordCrashes(ctx: Context) {
    val previous = Thread.getDefaultUncaughtExceptionHandler()
    if (previous is CrashRecorder) return
    Thread.setDefaultUncaughtExceptionHandler(CrashRecorder(java.io.File(ctx.filesDir, CRASH_FILE), previous))
}

private const val CRASH_FILE = "last-crash.txt"

private class CrashRecorder(val file: java.io.File, val previous: Thread.UncaughtExceptionHandler?) :
    Thread.UncaughtExceptionHandler {
    override fun uncaughtException(t: Thread, e: Throwable) {
        runCatching {
            val time = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.CANADA).format(Date())
            file.writeText("$time  thread ${t.name}\n" + e.stackTraceToString().take(12_000))
        }
        previous?.uncaughtException(t, e)
    }
}

/** The last recorded crash's stack trace, if any. */
fun lastCrash(ctx: Context): String? =
    runCatching { java.io.File(ctx.filesDir, CRASH_FILE).takeIf { it.exists() }?.readText() }.getOrNull()

fun recentExits(ctx: Context, count: Int = 5): String? {
    if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) return null
    val am = ctx.getSystemService(ActivityManager::class.java) ?: return null
    val exits = runCatching { am.getHistoricalProcessExitReasons(null, 0, count) }.getOrNull()
    if (exits.isNullOrEmpty()) return lastCrash(ctx)
    val time = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.CANADA)
    val crash = lastCrash(ctx)
    return buildString {
        if (crash != null) append("Last crash:\n").append(crash).append("\n\n")
        append("${Build.MANUFACTURER} ${Build.MODEL}, Android ${Build.VERSION.RELEASE}\n")
        exits.forEach { e ->
            append("\n${time.format(Date(e.timestamp))}  ${reasonName(e.reason)}")
            if (e.subReason() != null) append(" / ${e.subReason()}")
            append("\n  status ${e.status}, importance ${e.importance}, pss ${e.pss / 1024} MB, rss ${e.rss / 1024} MB")
            e.description?.takeIf { it.isNotBlank() }?.let { append("\n  ${it.take(300)}") }
            // ANR traces are text; native-crash tombstones are binary, so only ANRs get an excerpt.
            if (e.reason == ApplicationExitInfo.REASON_ANR) {
                runCatching { e.traceInputStream?.bufferedReader()?.useLines { it.take(25).toList() } }
                    .getOrNull()?.forEach { append("\n  | ").append(it) }
            }
            append('\n')
        }
    }
}

/** The hidden sub-reason is in toString() as "subreason=…"; it says which killer, e.g. for REASON_OTHER. */
private fun ApplicationExitInfo.subReason(): String? =
    Regex("subreason=([^ )]+)").find(toString())?.groupValues?.get(1)?.takeIf { it != "0" && it != "UNKNOWN" }

private fun reasonName(r: Int) = when (r) {
    ApplicationExitInfo.REASON_ANR -> "ANR"
    ApplicationExitInfo.REASON_CRASH -> "CRASH"
    ApplicationExitInfo.REASON_CRASH_NATIVE -> "CRASH_NATIVE"
    ApplicationExitInfo.REASON_DEPENDENCY_DIED -> "DEPENDENCY_DIED"
    ApplicationExitInfo.REASON_EXCESSIVE_RESOURCE_USAGE -> "EXCESSIVE_RESOURCE_USAGE"
    ApplicationExitInfo.REASON_EXIT_SELF -> "EXIT_SELF"
    ApplicationExitInfo.REASON_FREEZER -> "FREEZER"
    ApplicationExitInfo.REASON_INITIALIZATION_FAILURE -> "INITIALIZATION_FAILURE"
    ApplicationExitInfo.REASON_LOW_MEMORY -> "LOW_MEMORY"
    ApplicationExitInfo.REASON_OTHER -> "OTHER"
    ApplicationExitInfo.REASON_PACKAGE_STATE_CHANGE -> "PACKAGE_STATE_CHANGE"
    ApplicationExitInfo.REASON_PACKAGE_UPDATED -> "PACKAGE_UPDATED"
    ApplicationExitInfo.REASON_PERMISSION_CHANGE -> "PERMISSION_CHANGE"
    ApplicationExitInfo.REASON_SIGNALED -> "SIGNALED"
    ApplicationExitInfo.REASON_USER_REQUESTED -> "USER_REQUESTED"
    ApplicationExitInfo.REASON_USER_STOPPED -> "USER_STOPPED"
    else -> "reason $r"
}
