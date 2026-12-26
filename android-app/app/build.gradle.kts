plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.khorgos.monitor"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.khorgos.monitor"
        minSdk = 24
        targetSdk = 34
        versionCode = 210
        versionName = "2.1.0"
    }

    signingConfigs {
        create("release") {
            val ksPath = System.getenv("ANDROID_KEYSTORE_PATH") ?: "release.keystore"
            val ksFile = file(ksPath)
            if (ksFile.exists()) {
                storeFile = ksFile
                storePassword = System.getenv("ANDROID_KEYSTORE_PASS") ?: "khorgos2026"
                keyAlias = System.getenv("ANDROID_KEY_ALIAS") ?: "khorgos"
                keyPassword = System.getenv("ANDROID_KEY_PASS") ?: "khorgos2026"
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            val relKs = file(System.getenv("ANDROID_KEYSTORE_PATH") ?: "release.keystore")
            if (relKs.exists()) {
                signingConfig = signingConfigs.getByName("release")
            } else {
                signingConfig = signingConfigs.getByName("debug")
            }
        }
        debug {
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("org.jsoup:jsoup:1.18.1")
}
