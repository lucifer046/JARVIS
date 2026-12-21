import java.util.Properties

plugins {
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

android {
    namespace = "local.jarvis.jarvis_phone"
    compileSdk = flutter.compileSdkVersion
    ndkVersion = flutter.ndkVersion

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        // the Jarvis phone app (v1.31, D163); installed as an APK, never published to a store
        applicationId = "local.jarvis.jarvis_phone"
        // Android 11 (API 30) or newer: the fingerprint-locked approval key uses setUserAuthenticationParameters
        // (MainActivity.kt); the owner's phone runs Android 12+
        minSdk = 30
        targetSdk = flutter.targetSdkVersion
        // Uses the version code from pubspec.yaml. When using split APKs, 1000 * ABI_VERSION
        // is added automatically by Flutter. (https://developer.android.com/studio/build/configure-apk-splits#configure-APK-versions)
        // You can force using the value of versionCode by specifying the `-P force-version-code-ignoring-abi=true`
        // flag during build.
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    // F516: Android updates an app only with an APK signed by the same key. Releases were signed with each PC's own
    // debug key, so 0.1.47 (built on a new PC) couldn't update 0.1.45. Releases are signed with ONE release key now,
    // kept outside the repository (~/.jarvis/config/, 0600) and named in android/key.properties (git-ignored:
    // storeFile, storePassword, keyAlias, keyPassword). A build without that file keeps this PC's debug key.
    val releaseKey = Properties().apply {
        rootProject.file("key.properties").takeIf { it.exists() }?.inputStream()?.use { load(it) }
    }
    signingConfigs {
        if (releaseKey.getProperty("storeFile") != null) {
            create("release") {
                storeFile = file(releaseKey.getProperty("storeFile"))
                storePassword = releaseKey.getProperty("storePassword")
                keyAlias = releaseKey.getProperty("keyAlias")
                keyPassword = releaseKey.getProperty("keyPassword")
            }
        }
    }

    buildTypes {
        release {
            // the APK is installed by hand (adb, a file, or the app's own Update), never published to a store
            signingConfig = signingConfigs.findByName("release") ?: signingConfigs.getByName("debug")
        }
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

flutter {
    source = "../.."
}

dependencies {
    // BiometricPrompt with a CryptoObject: the fingerprint unlocks the Keystore key for one signature
    implementation("androidx.biometric:biometric:1.1.0")
}
