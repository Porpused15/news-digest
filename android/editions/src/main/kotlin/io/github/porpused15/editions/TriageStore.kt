package io.github.porpused15.editions

import android.content.Context
import androidx.datastore.core.CorruptionException
import androidx.datastore.core.DataMigration
import androidx.datastore.core.DataStore
import androidx.datastore.core.Serializer
import androidx.datastore.dataStore
import kotlinx.serialization.SerializationException
import java.io.File
import java.io.InputStream
import java.io.OutputStream

/** The reader's triage (Triage) in Jetpack DataStore: ordered, atomic writes on the phone. */
private object TriageSerializer : Serializer<Triage> {
    override val defaultValue = Triage()

    override suspend fun readFrom(input: InputStream): Triage = try {
        json.decodeFromString(Triage.serializer(), input.readBytes().decodeToString())
    } catch (e: SerializationException) {
        throw CorruptionException("unreadable triage", e)
    }

    override suspend fun writeTo(t: Triage, output: OutputStream) =
        output.write(json.encodeToString(Triage.serializer(), t).encodeToByteArray())
}

/** App 0.15 and older kept it in files/triage.json: read once, then removed. */
private class FromOldFile(context: Context) : DataMigration<Triage> {
    private val file = File(context.filesDir, "triage.json")
    override suspend fun shouldMigrate(currentData: Triage) = file.isFile
    override suspend fun migrate(currentData: Triage): Triage =
        runCatching { json.decodeFromString(Triage.serializer(), file.readText()) }.getOrDefault(currentData)
    override suspend fun cleanUp() { file.delete() }
}

val Context.triageStore: DataStore<Triage> by dataStore(
    fileName = "triage.json",
    serializer = TriageSerializer,
    produceMigrations = { ctx -> listOf(FromOldFile(ctx)) },
)
