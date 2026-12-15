plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.google.devtools.ksp")
}

android {
    namespace = "com.paper236.attendance"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.paper236.attendance"
        minSdk = 26
        targetSdk = 34
        versionCode = 2
        versionName = "0.2.0-debug"
        // Deliverable debug APK targets arm64-v8a only (nearly all current
        // phones) to keep the download size manageable; remove abiFilters
        // to build a universal APK for 32-bit/x86 devices.
        ndk { abiFilters += "arm64-v8a" }
    }

    buildTypes {
        debug {
            isMinifyEnabled = false
        }
        release {
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }

    packaging {
        resources {
            excludes += "/META-INF/{AL2.0,LGPL2.1}"
        }
    }
    // Keep the .onnx asset uncompressed so it can be memory-mapped/read fast
    // and so its presence/size in the APK is directly inspectable.
    androidResources {
        noCompress += "onnx"
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.activity:activity-ktx:1.9.2")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.4")

    // CameraX
    implementation("androidx.camera:camera-core:1.3.4")
    implementation("androidx.camera:camera-camera2:1.3.4")
    implementation("androidx.camera:camera-lifecycle:1.3.4")
    implementation("androidx.camera:camera-view:1.3.4")

    // ML Kit face detection, bundled-model variant (works fully offline;
    // no Google Play services model download needed).
    implementation("com.google.mlkit:face-detection:16.1.7")

    // Room persistence (enrollments + offline attendance queue)
    implementation("androidx.room:room-runtime:2.6.1")
    implementation("androidx.room:room-ktx:2.6.1")
    ksp("androidx.room:room-compiler:2.6.1")

    // WorkManager background sync
    implementation("androidx.work:work-runtime-ktx:2.9.0")

    // SFace embedding inference
    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.19.2")

    // HTTP to the FastAPI backend
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1")

    testImplementation("junit:junit:4.13.2")
}
