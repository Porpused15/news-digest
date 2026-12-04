package io.github.porpused15.editions

import android.content.Context
import java.io.File

/** The reader's triage (Triage) in one small file on the phone. */
class TriageStore(context: Context) {
    private val file = File(context.applicationContext.filesDir, "triage.json")

    fun load(): Triage =
        runCatching { json.decodeFromString<Triage>(file.readText()) }.getOrDefault(Triage())

    fun save(t: Triage) {
        val tmp = File(file.parentFile, "triage.json.tmp")
        tmp.writeText(json.encodeToString(Triage.serializer(), t))
        tmp.renameTo(file)
    }
}
