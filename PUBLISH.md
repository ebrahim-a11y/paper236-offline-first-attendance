# Release assets and binary files

This repository contains the reconstructed Paper 236 implementation. It is
not the authors' original source code.

Binary files are distributed as GitHub Release assets rather than committed
to git:

- `Paper236_Attendance_Debug.apk` — arm64-v8a debug APK, 75,532,899 bytes,
  SHA-256 `659e82f23c29e6e5c491342fe827351d20250d9c89fed2e5a9010436417330a3`.
  It was exercised in a small two-phone pilot on 15 Dec 2026; see
  `results/phone_pilot_2026-12-15/`.
- `face_recognition_sface_2021dec.onnx` — SFace model, 38,696,353 bytes,
  SHA-256 `0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79`.
  Place it at
  `android/app/src/main/assets/face_recognition_sface_2021dec.onnx`
  before building the Android app from source.

The Gradle wrapper JAR is not committed in this snapshot. Regenerate it
with Gradle 8.7 (`gradle wrapper --gradle-version 8.7` inside `android/`)
if your checkout does not contain it.
