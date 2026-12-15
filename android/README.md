# Android app (Paper 236 offline-first attendance)

Kotlin Android app, built to a debug APK in this workspace. See
`ANDROID_BUILD_REPORT.md` for toolchain versions, the SFace model
source/licence/hash, build/test results and honest limitations.
**Update (15 Dec 2026):** it was subsequently run on two physical phones in a small pilot; see `../results/phone_pilot_2026-12-15/`.

## What it does

CameraX preview + analysis → ML Kit face detection (bundled model, offline;
landmarks + contours + eye-open classification) → 5-point similarity
alignment to the canonical 112×112 template → SFace ONNX embedding
(ONNX Runtime Android, model bundled in `app/src/main/assets/`, Apache-2.0,
see `assets/NOTICE_SFace.txt`) → cosine matching with unknown rejection at
threshold 0.363 (OpenCV's published SFace cosine threshold; re-validate
before operational use) → Room offline queue → WorkManager/manual sync to
the FastAPI backend (`POST /events/batch`, same UUID idempotency contract
as `../backend/`).

- **Enroll**: enter employee ID, face the camera, tap Enroll. One 128-d
  embedding per employee is stored locally in Room.
- **Check-in / Check-out**: challenge-response liveness first (blink, then
  turn head to one side, then the other — ML Kit eye-open probabilities +
  head Euler angle Y, 25 s timeout), then matching. With an employee ID
  entered it verifies 1:1 against that enrollment; blank ID identifies 1:N.
  This liveness is a challenge-response check, **not** LBP/SVM and **not**
  MobileNetV2.
- **Offline**: accepted events are queued in Room with a UUID, persisted
  device UUID and epoch-ms timestamp, and sync when the backend is
  reachable. Backend 201/200 → SYNCED, 409 → CONFLICT (kept, shown in the
  queue counts, not auto-retried), anything else stays PENDING.
- **Backend URL** is editable on screen and persisted. Default is the
  placeholder LAN example `http://192.168.1.100:8000` — set it to the PC's
  LAN IP with phone and PC on the same Wi-Fi. Cleartext HTTP is permitted
  by `res/xml/network_security_config.xml` for local LAN testing only; use
  HTTPS for any real deployment.

## Build

Requires JDK 17 and Android SDK 34 (platform + build-tools 34.0.0), with
`ANDROID_HOME` set or `sdk.dir` in `android/local.properties`
(machine-specific, git-ignored):

```sh
cd android
./gradlew assembleDebug        # APK: app/build/outputs/apk/debug/app-debug.apk
./gradlew testDebugUnitTest    # JVM unit tests (matching/alignment/liveness/payload)
```

On Windows use `gradlew.bat` instead of `./gradlew`.

Package `com.paper236.attendance`, minSdk 26, targetSdk/compileSdk 34,
versionName `0.2.0-debug`, Gradle 8.7 via the checked-in wrapper.

**ABI filter:** `app/build.gradle.kts` currently sets
`ndk { abiFilters += "arm64-v8a" }` in `defaultConfig`, so a fresh build
is an **arm64-v8a-only** APK (nearly all current phones). Delete that
`ndk { abiFilters ... }` line and rebuild for a **universal** APK
(arm64-v8a + armeabi-v7a + x86 + x86_64, e.g. for emulators/32-bit
devices). The debug APK supplied with this package
(`Paper236_Attendance_Debug.apk`, 75,532,899 bytes, SHA-256
`659e82f23c29e6e5c491342fe827351d20250d9c89fed2e5a9010436417330a3`) is
the arm64-v8a build from the current source (64-bit ARM phones only).

The APK and SFace model binaries are **not committed to git**; see
`../PUBLISH.md` for the Release-asset details and hashes. Place the model
at `app/src/main/assets/face_recognition_sface_2021dec.onnx` before
building from source.

Implemented, compiled to a debug APK, and exercised in the small two-phone
pilot of 15 Dec 2026.
