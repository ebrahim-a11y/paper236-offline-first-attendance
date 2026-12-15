# Paper 236 phone test device notes

- Date started: 2026-12-14
- Phone model code: 23021RAAEG
- CPU: Snapdragon 685, octa-core max 2.80 GHz
- RAM: 8.0 GB
- Android: 15 (AQ3A.240829.003)
- OS: Xiaomi HyperOS 2.0.209.0.VMTMIXM
- Laptop: Windows
- Phone and laptop on same Wi-Fi: confirmed by Daniyal
- Laptop Python: 3.11.9
- Backend started successfully on 0.0.0.0:8000 at about 15:45 PKT
- Phone browser reached backend health endpoint successfully: status ok, stored_events 0
- Reconstruction APK installed and opened successfully; camera preview working; initial counts Enrolled 0, Queue pending 0, Synced 0, Conflicts 0
- Backend URL saved in app successfully
- EMP-001 enrolled successfully; Enrolled count 1
- Check-in trial 1 (~15:58 PKT): liveness failed/timed out; no attendance recorded; queue pending 0, synced 0, conflicts 0
- Check-in trial 2 (~16:01 PKT): liveness failed/timed out again; no attendance recorded; queue pending 0, synced 0, conflicts 0
- Third attempt guided: light in front of face (backlight in screenshots), phone farther, eyes open 2s then closed ~1s then open, head turns only when prompt advances; Daniyal asked to report furthest stage reached (1/3, 2/3 or 3/3) — result pending as of 16:13 PKT
- Liveness thresholds in code (Core.kt): both eyes >0.7 open, both <0.3 closed, head Euler Y beyond ±18 degrees on opposite sides, 25s timeout
- Resumed 2026-12-15 ~01:25 PKT: laptop IPv4 changed to 192.168.100.5 (was 172.17.245.236); backend restarted from repo folder with .\.venv\Scripts\python.exe -m backend.app; phone /health ok, stored_events 0; app Backend URL updated to http://192.168.100.5:8000; EMP-001 enrollment still present (Enrolled: 1), not re-enrolled.
- 01:34 PKT check-in attempt: "No face detected yet" (backlight), no attendance recorded.
- 01:37 PKT first successful CHECK_IN: matched EMP-001, cosine 0.495, liveness pass, queue pending 1; SYNC NOW -> pending 0, synced 1, conflicts 0. Server /events count 1, delivery_count 1; phone event time 01:37:11.175, server received 01:37:10.928 (phone clock ~247 ms ahead of laptop).
- ~01:44 PKT CHECK_OUT queued then synced (synced 2); server count 2 confirms CHECK_OUT at phone time 01:44:08.126, delivery_count 1, server ~282 ms behind phone time; cosine score not captured. A further attempt showed "No face detected yet" with the CHECK_OUT already queued.
- 01:51 PKT airplane-mode offline CHECK_IN: matched EMP-001, cosine 0.365 (threshold 0.363), liveness pass, queue pending 1, synced 2.
- 01:52 PKT airplane mode off + SYNC NOW: pending 0, synced 3, conflicts 0; server /events count 3, offline event delivery_count 1, original phone timestamp 01:51:03.099 preserved, received ~81.2 s after creation.
- ~02:00 PKT screen-photo attack rejected: liveness failed/timed out, no attendance recorded, queue pending 0, synced 3, conflicts 0 (single attempt, no liveness error rate). Single-phone Step 1 complete. Step 2 unknown-person test planned 2026-12-15 ~13:00 PKT with reminder set; needs a non-enrolled person, Employee ID empty, do not re-enroll EMP-001.
- Step 2 resumed 2026-12-15 ~13:11 PKT: laptop IPv4 back to 172.17.245.236 (gateway 172.17.240.1); backend /health ok, stored_events 3 (night events persisted); app baseline Enrolled 1, pending 0, synced 3, conflicts 0, Backend URL http://172.17.245.236:8000 saved.
- Step 2 unknown-person U1 (only one unknown participant available), 13:21-13:28 PKT, Employee ID blank: Trial 1 unknown rejected cosine 0.253, Trial 2 rejected 0.272, Trial 3 rejected 0.198 (threshold 0.363, liveness pass each), Trials 4-5 liveness failed/timed out before recognition. No false match, no attendance event; pending 0/synced 3/conflicts 0 and server /events count remained 3 (screenshot only, raw JSON text still not captured). Step 2 complete.
- Step 3 two-phone test started 2026-12-15 ~13:36 PKT: Daniyal confirmed a second Android phone is available; APK sent for install on phone 2 with same Wi-Fi and Backend URL http://172.17.245.236:8000. Awaiting phone-2 app screenshot plus its model/Android version; do not enroll/check in on phone 2 until baseline confirmed. APK is arm64-v8a only.

## Phone 2 (Step 3, 2026-12-15)
- vivo Y200, model V2424
- Android 16
- Snapdragon 685 octa-core, 8 GB + 8 GB RAM, 256 GB storage
- App baseline: Enrolled 0, Queue pending 0, Synced 0, Conflicts 0; Backend URL http://172.17.245.236:8000 saved
- ~13:55 PKT: U1 (the Step 2 unknown participant) enrolled on phone 2 as EMP-002; Enrolled 1, pending 0, synced 0, conflicts 0. EMP-001 was not reused for another person.
- Two-phone CHECK-IN round: phone 2 EMP-002 cosine 0.636, queued pending 1 (event 14:01:26.026); phone 1 EMP-001 cosine 0.697, queued pending 1 in screenshot (event 14:03:10.634). Both then showed pending 0 (phone 1 synced 4, phone 2 synced 1, conflicts 0) and raw /events JSON text was captured: count 5, two distinct device IDs, every delivery_count 1. Saved as `server_events_after_two_phone_checkin_sync_raw.json`.
- Important correction: this CHECK-IN round was NOT a simultaneous offline sync. Phone 2's event was received 14:05:57.680, 271,654 ms after creation (genuinely queued offline). Phone 1's event was received 14:03:11.048, only 414 ms after creation — Wi-Fi had stayed on despite airplane mode, so it auto-synced effectively online. Do not claim simultaneous/concurrent sync from this round.
- CHECK-OUT round in progress ~14:21 PKT with corrected protocol: airplane mode ON **and Wi-Fi OFF** on both phones, Employee ID blank on both, EMP-001 CHECK-OUT on phone 1 and EMP-002 CHECK-OUT on phone 2 (blink + head turns), both must show queue pending 1 before Wi-Fi is turned back on; then simultaneous SYNC NOW on countdown, expected server count 5 -> 7, then copy full /events text again.
