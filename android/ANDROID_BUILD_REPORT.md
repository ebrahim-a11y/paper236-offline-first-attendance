# Paper 236 Android — Build Report

> **Update (15 Dec 2026):** after this build report was written, the APK was run on two physical phones in a small pilot. See `../results/phone_pilot_2026-12-15/`. Statements below about no phone run describe the state at build time.

Date: 2026-12-12 (UTC). **The APK was built for real in this workspace. It has
never been run on a physical phone or an emulator.** No on-device recognition,
liveness, camera or sync behaviour is claimed; everything below is build,
unit-test and desktop/API-level evidence only.

## Deliverable

- APK: `Paper236_Attendance_Debug.apk` (copied to the goal files folder;
  build output `app/build/outputs/apk/debug/app-debug.apk`)
- Size: 155,617,170 bytes (149 MiB — universal APK: all 4 ABIs of ONNX
  Runtime + ML Kit native libraries, plus the 37 MB SFace model; ABI splits
  would shrink it, not done for this debug build)
- SHA-256: `5ce3a774a7f65ccd6f05e4d24eb60ecc2f7f7644eaacbb058dbf454ac0c1755b`
- Package: `com.paper236.attendance`, versionCode 2, versionName `0.2.0-debug`
- minSdk 26, targetSdk 34, compileSdk 34
- Signed with the standard Android debug key (apksigner verified;
  cert DN `C=US, O=Android, CN=Android Debug`)
- Model asset verified inside APK: `assets/face_recognition_sface_2021dec.onnx`
  (38,696,353 bytes, uncompressed) plus `assets/NOTICE_SFace.txt`; ML Kit
  bundled face models (`assets/models_bundled/*`) and
  `libonnxruntime.so`/`libface_detector_v2_jni.so` for arm64-v8a,
  armeabi-v7a, x86, x86_64 all present (`unzip -l` inspected).

## Toolchain (installed under `~/workspace/paper-236/toolchain/`)

| Component | Version |
|---|---|
| JDK | Temurin OpenJDK 17.0.21.1+2 (`jdk-17/`) |
| Gradle | 8.7 (wrapper generated with `gradle wrapper --gradle-version 8.7`; `gradlew`, `gradlew.bat`, `gradle/wrapper/` now in repo) |
| Android cmdline-tools | 12.0 (11076708), `sdkmanager --version` = 12.0 |
| SDK platform | `platforms;android-34` r3 (platform-34-ext7_r03.zip, SHA-1 verified against repository2-1.xml) |
| Build-tools | 34.0.0 (build-tools_r34-linux.zip, SHA-1 verified; aapt2 2.19-10229193) |
| Platform-tools | 37.0.4 (adb 1.0.41, SHA-1 verified) |
| AGP / Kotlin / KSP | 8.5.2 / 2.0.20 / 2.0.20-1.0.25 |
| Gradle memory | `org.gradle.jvmargs=-Xmx1536m`, `org.gradle.workers.max=2` in `gradle.properties` |

SDK licences: hash files written to `android-sdk/licenses/`
(`android-sdk-license`, `android-sdk-preview-license`), the standard CI
acceptance mechanism.

### Sandbox network deviation (important, honest)

Java TCP — including localhost daemon/worker sockets and Maven downloads —
is blocked in this sandbox (`other_tcp=Deny`; a Java socket gets a plain-text
permission notice instead of a connection). Therefore, in this environment
only:

- SDK packages and all Maven artifacts were downloaded with curl/Python
  (sanctioned HTTP via proxy) into `toolchain/maven-local/`
  (`toolchain/fetch_maven.py`, `toolchain/fetch_one.sh`), and Gradle ran
  `--offline` against that local repo via `toolchain/local-repo.init.gradle`.
  The shipped project is unchanged: normal `google()` / `mavenCentral()` /
  `gradlePluginPortal()` repositories, and on a normal machine
  `./gradlew assembleDebug` downloads everything itself.
- Gradle ran in-process (`--no-daemon -Dorg.gradle.jvmargs=` with
  `GRADLE_OPTS=-Xmx1536m`, Kotlin compiler `in-process`) because the
  single-use daemon / Kotlin daemon communicate over localhost TCP.
- `sdkmanager` could not download packages itself (same Java TCP block);
  the exact official package zips it would fetch were downloaded instead
  and SHA-1-verified. The wrapper distribution download likewise could not
  be exercised here; the identical Gradle 8.7 binary was used directly.
- Gradle's `testDebugUnitTest` executor also forks a localhost-TCP worker,
  so that task cannot complete here. The unit tests were run with JUnitCore
  directly on the Gradle-compiled classes (same tests, same JUnit 4.13.2).

None of this affects the APK contents; it only changes how dependencies
reached the build machine.

## Dependencies (app)

CameraX 1.3.4 (core/camera2/lifecycle/view), ML Kit face-detection 16.1.7
(bundled-model variant, offline), Room 2.6.1 (runtime/ktx/compiler via KSP),
WorkManager 2.9.0, ONNX Runtime Android 1.19.2, OkHttp 4.12.0,
kotlinx-coroutines-android 1.8.1, core-ktx 1.13.1, activity-ktx 1.9.2,
lifecycle-runtime-ktx 2.8.4, JUnit 4.13.2 (tests). UI is programmatic Views
(no Compose) for build reliability.

## SFace model

- File: `face_recognition_sface_2021dec.onnx`, bundled in
  `app/src/main/assets/` (uncompressed via `noCompress += "onnx"`).
- Source: https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx
- Size: 38,696,353 bytes
- SHA-256: `0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79`
  (matches the hash published for the upstream file)
- Licence: Apache-2.0 — the OpenCV Zoo SFace directory states all files in
  it are licensed under Apache 2.0, so bundling is permitted; attribution in
  `assets/NOTICE_SFace.txt`. No first-run download needed.
- Input/output (verified on desktop ONNX Runtime): `data` [1,3,112,112] →
  `fc1` [1,128].
- Preprocessing: aligned 112×112, RGB, raw 0–255 float, NCHW. Verified
  empirically against OpenCV 5.1.0 `FaceRecognizerSF.feature` on the same
  image: cosine = 1.0 (0.9999999999986936), max abs diff 1.25e-6
  (`results/sface_preprocessing_check.log`). Wrong variants score 0.878
  (BGR) / 0.160 (normalised), so the Android preprocessing matches OpenCV.

## What was implemented

- **UI** (`ui/MainActivity.kt`, programmatic Views): CameraX preview,
  employee-ID input, backend-URL settings field (persisted in
  SharedPreferences, default placeholder LAN example
  `http://192.168.1.100:8000`), Enroll / Check-in / Check-out / Sync now /
  Save URL buttons, status text, enrolled/pending/synced/conflict counts.
  Runtime camera-permission handling. Front camera with back-camera fallback.
- **Detection + alignment** (`face/FaceEngine.kt`): ML Kit accurate mode,
  landmarks + contours + classification enabled, largest face. Alignment is
  a least-squares 5-point **similarity transform** (rotation + uniform scale
  + translation, closed-form Umeyama without reflection) from ML Kit
  landmarks (eyes sorted by image x, nose base, mouth corners sorted by x)
  to the canonical 112×112 template
  (38.2946,51.6963 / 73.5318,51.5014 / 56.0252,71.7366 / 41.5493,92.3655 /
  70.7299,92.2041). Fallbacks: exact 2-point eye similarity, then bbox
  crop+resize only if eyes are missing. This replaces the old bbox-only crop.
- **Embedding + matching** (`core/Core.kt`, `face/FaceEngine.kt`): SFace via
  ONNX Runtime Android, 128-d embedding stored per employee in Room
  (CSV column). Cosine similarity; unknown rejection at **0.363**, OpenCV's
  published SFace cosine threshold (LFW row). That value comes from the
  model's benchmark, not from any validation on a deployment population —
  re-validate before operational use. Check-in verifies 1:1 when an
  employee ID is entered, otherwise identifies 1:N; best score is shown.
- **Liveness** (`core/Core.kt` `LivenessTracker`): honest ML Kit
  **challenge-response** — blink (eye-open probabilities >0.7 → <0.3 → >0.7),
  then head turn to one side (|Euler Y| > 18°), then the other side, 25 s
  timeout. Labelled as challenge-response in code, UI and docs. It is
  **not** LBP/SVM and **not** MobileNetV2. A printed photo cannot blink/turn;
  video replay or a mask may still pass. Not a certified PAD system.
- **Offline queue + sync** (`data/Db.kt`, `sync/Sync.kt`): Room tables for
  enrollments and queue events (UUID, employeeId, persisted device UUID,
  epoch-ms timestamp, CHECK_IN/CHECK_OUT, PENDING/SYNCED/CONFLICT status,
  attempts, last error). Sync (WorkManager with network constraint +
  exponential backoff, enqueued on start and after each event, plus manual
  Sync now) POSTs the exact backend payload to `{base}/events/batch`:
  `{"events":[{"event_uuid":…,"employee_id":…,"device_id":…,"event_timestamp_epoch_ms":…,"attendance_state":…}]}`.
  Per-event `status_code`: 201/200 → SYNCED, 409 → CONFLICT (kept, shown,
  not auto-retried), anything else/network failure stays PENDING.
- **Cleartext**: `res/xml/network_security_config.xml` permits cleartext
  HTTP for local LAN testing only (backend URL is user-editable, so it
  cannot be host-scoped). Documented in the file, UI and README: use HTTPS
  for any real deployment.

## Former blockers — status now

| Blocker (phone test plan, 2026-12-11) | Status |
|---|---|
| Placeholders throw `NotImplementedError`, no model weights | **Fixed** — real SFace ONNX bundled + ONNX Runtime inference; no placeholders remain |
| `captureAndProcess()` never called, no Enroll/Check-in UI | **Fixed** — full UI wired to analysis frames, enroll/check-in/check-out/sync |
| Backend URL `http://10.0.2.2:8000` emulator-only, no cleartext config | **Fixed** — editable persisted URL, LAN placeholder default, cleartext config for local testing |
| No Gradle wrapper, never compiled, missing coroutine `await()` dep | **Fixed** — wrapper generated, clean build succeeds, no `await()` used (listeners + coroutines declared) |
| Bbox crop instead of landmark alignment | **Fixed** — 5-point similarity alignment (eye/bbox fallbacks documented) |
| Liveness not plugged in / must be labelled honestly | **Fixed** — ML Kit challenge-response, labelled as such everywhere |
| No end-to-end Android test on a device | **Still open** — APK built but never run on phone/emulator; the small honest pilot in the phone test plan is still required |

## Build and test evidence

- Clean build: `clean assembleDebug compileDebugUnitTestKotlin` —
  **BUILD SUCCESSFUL in 1m 55s, 42 actionable tasks** (full log:
  `results/android_build.log`). One compile error was found and fixed along
  the way (`onRequestPermissionsResult` signature); remaining warnings are
  deprecations only.
- JVM unit tests (`app/src/test/.../CoreTest.kt`, 9 tests: cosine/identify/
  threshold, embedding CSV round-trip, 5-point + eye-only alignment,
  liveness sequence + static-photo timeout, exact backend payload JSON +
  escaping, sync outcome mapping): **OK (9 tests)** via JUnitCore on the
  Gradle-compiled classes (`results/android_unit_tests.log`; see sandbox
  note above for why not `testDebugUnitTest` here). One test bug was found
  and fixed (timeout boundary).
- Backend tests: `python3 -m pytest tests/ -q` in a venv —
  **13 passed** (1 deprecation warning).
- API-level simulation (desktop only, **not** a phone test): real FastAPI
  backend run locally, exact Android-shaped batch payload POSTed —
  new events 201/201, identical re-send 200/200 `duplicate=true`
  delivery_count 2, same-UUID-different-payload 409 conflict with original
  preserved and audit row written, single POST 201, `/health` 3 stored
  events (`results/android_payload_simulation.log`).
- SFace preprocessing equivalence vs OpenCV: cosine 1.0
  (`results/sface_preprocessing_check.log`).

## Honest limitations

- **Never run on a device or emulator.** CameraX/ML Kit behaviour, frame
  conversion on real hardware, front-camera mirroring, eye-open/head-angle
  thresholds, SFace scores on real faces, Room/WorkManager behaviour and
  LAN sync from a phone are all unvalidated. The phone test plan's small
  pilot (3–5 enrolled, unenrolled attempts, printed-photo attempt, offline
  queue + reconnect) is still the required next step, and its results must
  be reported as raw counts, not headline accuracy.
- Threshold 0.363 is OpenCV's published benchmark value, not tuned here.
- Alignment depends on ML Kit landmark quality; nose-base landmark is used
  as the template nose point (YuNet/OpenCV use nose tip — small systematic
  difference, unmeasured on device).
- One embedding per employee from a single enrollment frame; no quality
  gating beyond face presence/freshness, no multi-template averaging.
- Challenge-response liveness deters printed photos only; no PAD
  certification, replay/mask resistance unknown.
- Cleartext HTTP is for same-Wi-Fi LAN testing only.
- Debug build, universal APK (149 MiB), debug signing key — not a release
  artifact. This build does not validate any previously reported
  large-scale figures.

## Addendum — arm64-v8a deliverable APK (2026-12-13)

The universal APK above (155,617,170 bytes, SHA-256 `5ce3a774...c1755b`)
was superseded as the deliverable by an arm64-v8a-only rebuild from the
same source with `ndk { abiFilters += "arm64-v8a" }` in
`app/build.gradle.kts` (remove that line to rebuild universal):

- File: `Paper236_Attendance_Debug.apk`
- Size: 75,532,899 bytes
- SHA-256: `659e82f23c29e6e5c491342fe827351d20250d9c89fed2e5a9010436417330a3`
- Contents verified by `unzip -l`: only `lib/arm64-v8a/` native libraries
  (ONNX Runtime + ML Kit), SFace asset + NOTICE present; `aapt dump
  badging`: package `com.paper236.attendance`, versionCode 2,
  versionName `0.2.0-debug`, minSdk 26, targetSdk 34; `apksigner verify`:
  debug certificate `C=US, O=Android, CN=Android Debug`.
- Installs on 64-bit ARM phones (nearly all current Android phones);
  not on 32-bit-only or x86 devices.
- Rebuild: `assembleDebug compileDebugUnitTestKotlin` BUILD SUCCESSFUL;
  9 JVM unit tests re-run OK (JUnitCore); backend suite 13 passed.
- Still never run on a phone or emulator.
