# Environment (actual runs)

> **Update (15 Dec 2026):** after the desktop/Android build environments below were recorded, the APK was run on two physical phones. Pilot device details are in `phone_pilot_2026-12-15/DEVICE_NOTES.md`.

Two separate environments: the desktop experiment run (2026-12-11, below)
and the later Android build (2026-12-12, final section). Statements in the
first section describe the 2026-12-11 run only.

- Date: 2026-12-11 (UTC; run started 07:48 UTC)
- OS: Linux x86_64 (kernel 7.0.0-56-generic), container/VM
- Python: 3.12.3, in a project venv (`python3 -m venv .venv`; system pip is
  externally managed / PEP 668, so `--user` installs were not used)
- Packages (venv): fastapi 0.167.0, uvicorn 0.56.0, httpx 0.29.0,
  pytest 9.2.0, pydantic 2.14.4, starlette 1.10.0, numpy 2.5.5,
  opencv-python-headless 5.1.0.95, scikit-learn 1.10.0
- Java / Gradle / adb / Android SDK: **not present in this 2026-12-11
  desktop run** (`which java gradle adb sdkmanager` returned nothing), so
  no Android build was attempted then. A toolchain was installed later
  and the app was compiled on 2026-12-12 — see the Android build section
  below. It has still not been run on any device/emulator.
- TensorFlow: not installed; MobileNetV2 liveness model is definition-only,
  untrained.
- Biometric models downloaded from the official OpenCV Zoo
  (github.com/opencv/opencv_zoo) for the smoke test; the desktop copies
  under `../biometric/models/` are not redistributed (see
  `../biometric/download_models.py`). The same SFace file is additionally
  bundled, unmodified and under its Apache-2.0 licence, in the Android app
  assets (`../android/app/src/main/assets/`, with `NOTICE_SFace.txt`)
  because the app needs it at runtime:
  - face_detection_yunet_2023mar.onnx — SHA-256
    8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4
  - face_recognition_sface_2021dec.onnx — SHA-256
    0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79
- Datasets: none. No LFW, no NUAA, no real face images. Attendance events
  are synthetic; biometric smoke images are synthetic noise/gradients.
- Clients: **simulated** desktop Python processes with independent local
  SQLite databases — not physical Android devices. Clock skew, offline
  periods, ack-loss and delays are injected simulations, labelled as such
  in every result file.
- Note: HTTP clients use `trust_env=False` so local experiment traffic is
  never routed through any proxy configured in the environment.

## Android build environment (2026-12-12)

Full detail, including a sandbox-network deviation that affected only how
dependencies reached the build machine, is in
`../android/ANDROID_BUILD_REPORT.md`; the build log is
`android_build.log` in this folder.

- Date: 2026-12-12 (UTC). Clean build `clean assembleDebug
  compileDebugUnitTestKotlin`: **BUILD SUCCESSFUL**, 42 actionable tasks.
- JDK: Temurin OpenJDK 17.0.21.1+2. Gradle 8.7 (wrapper now checked in).
- Android SDK: cmdline-tools 12.0, platform `android-34` r3, build-tools
  34.0.0, platform-tools 37.0.4. AGP 8.5.2, Kotlin 2.0.20, KSP
  2.0.20-1.0.25.
- App: package `com.paper236.attendance`, minSdk 26, target/compileSdk 34,
  versionCode 2, versionName `0.2.0-debug`, debug signing key.
- APK produced: 75,532,899 bytes, arm64-v8a only (an earlier universal all-ABI build was 155,617,170 bytes), SHA-256
  `659e82f23c29e6e5c491342fe827351d20250d9c89fed2e5a9010436417330a3`.
  Current source additionally sets `abiFilters += "arm64-v8a"` in
  `../android/app/build.gradle.kts` (added after this APK was built), so a
  rebuild from current source is arm64-v8a-only unless that line is
  removed.
- JVM unit tests: 9 tests, OK (`android_unit_tests.log`).
- **The APK was not run on a physical phone or emulator.** On-device
  behaviour (camera, ML Kit detection on real faces, matching, liveness,
  Room/WorkManager, LAN sync) is unvalidated.
