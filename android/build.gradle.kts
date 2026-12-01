// AGP 9 compiles Kotlin itself ("built-in Kotlin"); the Compose and serialization plugins
// align the Kotlin version to theirs.
plugins {
    id("com.android.application") version "9.5.3" apply false
    id("org.jetbrains.kotlin.plugin.compose") version "2.4.21" apply false
    id("org.jetbrains.kotlin.plugin.serialization") version "2.4.21" apply false
    id("io.github.takahirom.roborazzi") version "1.80.0" apply false
}
