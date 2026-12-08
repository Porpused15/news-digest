plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.plugin.compose")
    id("org.jetbrains.kotlin.plugin.serialization")
    id("io.github.takahirom.roborazzi")
}

android {
    namespace = "io.github.porpused15.editions"
    // Compile against the newest API the libraries need; targetSdk (runtime behaviour) stays 36.
    compileSdk {
        version = release(37) { minorApiLevel = 2 }
    }

    defaultConfig {
        applicationId = "io.github.porpused15.editions"
        minSdk = 26
        targetSdk = 36
        versionCode = 22
        versionName = "0.22"
    }

    // Two apps from one codebase: Digest Editions, and Digest Lab (its own app id, installs beside
    // it) reading the lab pipeline's editions (lab_run.py), with "How it was covered".
    flavorDimensions += "app"
    productFlavors {
        create("standard") {
            dimension = "app"
            buildConfigField("Boolean", "LAB", "false")
        }
        create("lab") {
            dimension = "app"
            applicationIdSuffix = ".lab"
            versionNameSuffix = "-lab"
            buildConfigField("Boolean", "LAB", "true")
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }
    testOptions { unitTests { isIncludeAndroidResources = true } }
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2026.11.01")
    implementation(composeBom)
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-core")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    debugImplementation("androidx.compose.ui:ui-tooling")
    debugImplementation("androidx.compose.ui:ui-test-manifest")

    implementation("androidx.core:core-ktx:1.19.1")
    implementation("androidx.activity:activity-compose:1.13.0")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.11.1")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.11.1")
    implementation("androidx.navigation:navigation-compose:2.10.2")
    implementation("androidx.work:work-runtime-ktx:2.12.0")
    implementation("androidx.browser:browser:1.10.0")
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.13.0")
    implementation("androidx.datastore:datastore:1.3.0")
    implementation("sh.calvin.reorderable:reorderable:3.1.0")  // drag to reorder in a lazy list (Compose has none built in)
    implementation("com.squareup.okhttp3:okhttp:4.12.0")  // the same one Coil uses for pictures
    implementation("io.coil-kt.coil3:coil-compose:3.6.3")
    implementation("io.coil-kt.coil3:coil-network-okhttp:3.6.3")

    testImplementation("junit:junit:4.13.2")
    testImplementation("org.robolectric:robolectric:4.18.1")
    testImplementation("androidx.test.ext:junit:1.3.0")
    testImplementation(composeBom)
    testImplementation("androidx.compose.ui:ui-test-junit4")
    testImplementation("io.github.takahirom.roborazzi:roborazzi:1.80.0")
    testImplementation("io.github.takahirom.roborazzi:roborazzi-compose:1.80.0")
    testImplementation("io.github.takahirom.roborazzi:roborazzi-junit-rule:1.80.0")
}
