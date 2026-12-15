# Paper ID 236 — Offline-First Face Recognition Attendance (Reconstructed Implementation)

> **Honest provenance:** this is a *reconstructed* implementation written for
> reproducibility review. It is **not** the authors' original code (the
> original source and raw experimental files were unavailable), and no
> Attendance events in the desktop experiments are **synthetic** and the
> desktop clients are **simulated** processes. Separately, the Android app
> was exercised in a small two-phone pilot on 15 Dec 2026 (two enrolled
> participants, one unknown participant before enrolment, one screen-photo
> attempt, and seven server events; see
> `results/phone_pilot_2026-12-15/`). That pilot is functional evidence at
> small scale, not population-level biometric validation. No LFW/NUAA biometric accuracy is
> claimed: no such dataset was supplied, so the recognition/liveness
> evaluation scripts were not run on real data.

## Layout

- `backend/` — FastAPI + SQLite. `POST /events`, `POST /events/batch`,
  `GET /events`, `GET /audit`, `GET /health`. First-write-wins idempotency:
  identical retransmission → 200 `duplicate=true`, `delivery_count++`,
  record unchanged; same UUID with a different payload → 409, original
  preserved, `audit_trail` row. `event_timestamp_epoch_ms` (integer) is
  preserved exactly; `server_received_at_epoch_ms` is stored separately.
- `client/` — simulated offline-first client: independent local SQLite
  queue per client, offline creation, sync with retries/backoff, ack
  handling, ack-loss / delay / offline hooks.
- `verification/verify_records.py` — independent field-by-field
  local-vs-server comparison → JSON + CSV (correct / missing / unexpected /
  duplicated / altered).
- `experiments/` — `run_all.py` plus concurrent multi-client
  (2/3/5/10 simulated clients), conflict, and timestamp experiments.
  Outputs land in `results/` from actual runs.
- `tests/` — pytest suite (backend, client/verification, biometric
  interfaces).
- `android/` — Kotlin Android app: CameraX preview/analysis, ML Kit face
  detection/alignment, bundled SFace ONNX embedding
  (`app/src/main/assets/face_recognition_sface_2021dec.onnx`, Apache-2.0,
  see `app/src/main/assets/NOTICE_SFace.txt`), cosine matching with unknown
  rejection, ML Kit **challenge-response** liveness (explicitly **not**
  LBP/SVM and **not** MobileNetV2), Room offline queue, WorkManager/manual
  sync, enrollment, and an editable/persisted backend URL for LAN testing.
  Implemented, compiled to a debug APK, and exercised in the small
  two-phone pilot documented under `results/phone_pilot_2026-12-15/`.
- `biometric/` — desktop pipeline interfaces, YuNet/SFace (OpenCV Zoo)
  implementation, cosine matching with unknown rejection, LBP+SVM liveness
  baseline, MobileNetV2 liveness definition (untrained), and evaluation
  scripts that accept user-supplied LFW/NUAA-style dataset paths.
- `results/` — generated JSON/CSV/logs from actual runs (see below).
- `docs/` — `PROVENANCE.md` and a numerical audit script/output that
  recomputes previously reported manuscript values from their printed
  counts.
- `results/phone_pilot_2026-12-15/` — device notes, attempt log, pilot
  summary, and raw server-event JSON from the two-phone pilot.

## Backend: setup and run

Requires Python 3.12 (the version used for the included results).
`requirements.txt` installs FastAPI/uvicorn/httpx/pytest/numpy plus
opencv-python-headless and scikit-learn (the last two are only needed for
the `biometric/` desktop pipeline and smoke test, but they are listed in
`requirements.txt`, so a plain install includes them).

Linux / macOS:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
# Run the backend (binds 0.0.0.0:8000 by default, so a phone on the
# same Wi-Fi/LAN can reach it at http://<this-PC-LAN-IP>:8000):
.venv/bin/python -m backend.app
```

Windows (PowerShell):

```powershell
py -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m backend.app
```

Windows (cmd.exe): same commands; `.venv\Scripts\python -m backend.app`.

### Backend environment variables (exactly what `backend/app.py` supports)

| Variable | Default | Meaning |
|---|---|---|
| `HOST` | `0.0.0.0` | Bind address. Default `0.0.0.0` = reachable from other devices on the LAN (needed for phone testing). Set `HOST=127.0.0.1` to restrict to this machine only. |
| `PORT` | `8000` | TCP port. |
| `ATTENDANCE_DB` | `attendance_server.db` | SQLite database file path. |

Examples:

```bash
# Linux/macOS: LAN-reachable, custom port and DB file
HOST=0.0.0.0 PORT=8000 ATTENDANCE_DB=attendance_server.db .venv/bin/python -m backend.app
# Linux/macOS: this machine only
HOST=127.0.0.1 .venv/bin/python -m backend.app
```

```powershell
# Windows PowerShell equivalents
$env:HOST = "0.0.0.0"; $env:PORT = "8000"; $env:ATTENDANCE_DB = "attendance_server.db"
.venv\Scripts\python -m backend.app
```

```bat
:: Windows cmd.exe equivalents
set HOST=0.0.0.0
set PORT=8000
set ATTENDANCE_DB=attendance_server.db
.venv\Scripts\python -m backend.app
```

Check it is up: open `http://127.0.0.1:8000/health` on the same PC, or
`http://<this-PC-LAN-IP>:8000/health` from another device on the same
Wi-Fi. There is **no authentication and no TLS** — local LAN testing only;
do not expose this backend to the internet.

Note on the entrypoint: `python -m backend.app` is the supported way to
start it (it reads `HOST`/`PORT`/`ATTENDANCE_DB` as above). The module-level
`app` object in `backend/app.py` is only created when `ATTENDANCE_DB` is
set, so `uvicorn backend.app:app` without `ATTENDANCE_DB` set will not
work; if you use uvicorn directly, set `ATTENDANCE_DB` first and pass
`--host`/`--port` yourself.

## Android app: build

Requires **JDK 17** and **Android SDK 34** (platform `android-34` +
build-tools `34.0.0`), with `ANDROID_HOME` set or `sdk.dir` in
`android/local.properties` (that file is machine-specific and git-ignored).

```bash
cd android
./gradlew assembleDebug        # APK: app/build/outputs/apk/debug/app-debug.apk
./gradlew testDebugUnitTest    # JVM unit tests (matching/alignment/liveness/payload)
```

On Windows use `gradlew.bat assembleDebug` instead of `./gradlew`.

Package `com.paper236.attendance`, minSdk 26, targetSdk/compileSdk 34,
versionName `0.2.0-debug`. Gradle 8.7 via the checked-in wrapper
(`gradlew`, `gradlew.bat`, `gradle/wrapper/`).

**ABI filter:** `android/app/build.gradle.kts` currently sets
`ndk { abiFilters += "arm64-v8a" }` in `defaultConfig`, so a fresh build
produces an **arm64-v8a-only** APK (nearly all current phones). To build a
**universal** APK (arm64-v8a + armeabi-v7a + x86 + x86_64, e.g. for
emulators or older 32-bit devices), delete that `ndk { abiFilters ... }`
line and rebuild. The debug APK supplied with this package
(`Paper236_Attendance_Debug.apk`, 75,532,899 bytes, SHA-256
`659e82f23c29e6e5c491342fe827351d20250d9c89fed2e5a9010436417330a3`) is
the arm64-v8a build from the current source; it installs on 64-bit ARM
phones (nearly all current Android phones) but not on 32-bit-only or x86
devices. An earlier universal (all-ABI) build was 155,617,170 bytes.

**Binary assets are not committed to git.** The debug APK and the SFace
model (`face_recognition_sface_2021dec.onnx`, 38,696,353 bytes,
Apache-2.0, SHA-256
`0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79`) are
provided as GitHub Release assets when available. Before building from
source, place the model at
`android/app/src/main/assets/face_recognition_sface_2021dec.onnx`.
The Gradle wrapper JAR is also a binary and is not included in this
snapshot; regenerate it with a local Gradle 8.7 installation
(`gradle wrapper --gradle-version 8.7` inside `android/`) if needed.

The app was run on two physical phones in the 15 Dec 2026 pilot. Camera,
detection, matching, challenge-response liveness, offline queueing and LAN
sync all functioned in that small trial, including genuine failures that
are retained in the log. See `android/README.md` for what it does and
`android/ANDROID_BUILD_REPORT.md` for toolchain versions, model
source/licence/hash, build/test evidence and limitations.

## Tests and experiments

Linux/macOS (Windows: replace `.venv/bin/python` with
`.venv\Scripts\python`):

```bash
.venv/bin/python -m pytest tests/ -q
.venv/bin/python -m experiments.run_all results
# optional biometric smoke test (synthetic non-biometric images only):
.venv/bin/python -m biometric.download_models
.venv/bin/python -m biometric.smoke_test
# verify a run manually against a running backend:
.venv/bin/python -m verification.verify_records --local client.db \
    --server-url http://127.0.0.1:8000 --out-prefix results/verify
# recognition / liveness evaluation (requires your own dataset):
.venv/bin/python -m biometric.evaluate_recognition --root /path/to/lfw
.venv/bin/python -m biometric.evaluate_liveness --root /path/to/nuaa  # live/ + spoof/
```

Android unit tests: `cd android && ./gradlew testDebugUnitTest`
(Windows: `gradlew.bat testDebugUnitTest`).

## `results/` contents

All files are outputs of actual runs (synthetic events, simulated clients;
see `results/ENVIRONMENT.md` for the run environment):

- `ENVIRONMENT.md` — desktop experiment environment (2026-12-11) and the
  later Android build environment (2026-12-12).
- `run_all.log`, `run_all_summary.json` — full experiment suite run.
- `concurrent_clients.{json,csv}` — 2/3/5/10 simulated-client concurrent
  sync results (2,750 synthetic events total).
- `verify_{2,3,5,10}clients.{json,csv}` — independent field-by-field
  local-vs-server verification for each client configuration.
- `conflict_tests.{json,csv}` — identical-retransmission (200 duplicate)
  and changed-payload (409) conflict tests, incl. 8-way concurrent
  conflict.
- `timestamp_tests.{json,csv}` — exact epoch-ms preservation (200 events,
  0 mismatches), out-of-order delivery, simulated clock skew.
- `pytest.log` — backend/client/biometric-interface test run (13 passed).
- `biometric_smoke_test.json` — YuNet/SFace loading + detection code path
  on synthetic non-biometric images only (no accuracy claim).
- `android_build.log` — Android clean debug build log (BUILD SUCCESSFUL).
- `android_unit_tests.log` — Android JVM unit tests (9 tests, OK).
- `android_payload_simulation.log` — desktop API-level check that the exact
  Android-shaped batch payload is accepted by the backend (201/200
  duplicate/409). This is **not** a phone test.
- `phone_pilot_2026-12-15/` — two-phone pilot log, device notes, summary,
  and raw `/events` JSON (7 server events, 2 device IDs, delivery_count 1).
- `sface_preprocessing_check.log` — desktop check that the Android SFace
  preprocessing matches OpenCV's `FaceRecognizerSF` (cosine 1.0 on the
  test image).

## What is / isn't validated

Validated by the included runs: backend idempotency/conflict semantics,
offline queue + retry/ack-loss recovery (simulated clients), concurrent
simulated-client sync integrity, exact epoch-ms preservation in software,
verification tooling, YuNet/SFace model loading + detection code path on
synthetic noise images, Android compilation to a debug APK and its JVM
unit tests, and desktop-level equivalence of the SFace preprocessing and
of the Android sync payload shape.

Not validated at scale: population-level face-recognition or liveness
accuracy (LFW/NUAA not run; the phone pilot had two enrolled participants,
one unknown participant and one screen-photo attempt), exact simultaneous
server receipt from two phones (the two devices independently queued
offline and later synchronised, but receipts were not simultaneous),
demographic performance, latency distributions, and production
security/scaling. The
challenge-response liveness check in the app is neither the evaluated
LBP/SVM baseline nor the proposed MobileNetV2 model, and no attack-type
effectiveness is claimed for it.
