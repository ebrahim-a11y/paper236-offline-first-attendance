# Paper 236 physical-phone pilot summary

Dates: 2026-12-14 to 2026-12-15 (Asia/Karachi)
Device: Xiaomi 23021RAAEG, Android 15, HyperOS 2
Backend: Windows laptop, FastAPI/Uvicorn on local Wi-Fi

## Recorded outcomes
- Enrollment: EMP-001 succeeded; 128-d SFace embedding stored locally.
- Genuine check-in attempts before first success: 2 liveness failures and 1 no-face-detected attempt.
- Successful online CHECK_IN: EMP-001, cosine 0.495, liveness pass, queued then synced.
- Successful CHECK_OUT: EMP-001, liveness pass, synced; cosine score was not captured.
- One subsequent CHECK_OUT attempt: no face detected; no event created by that attempt.
- Airplane-mode CHECK_IN: EMP-001, cosine 0.365, liveness pass, queued offline.
- Offline event synced after reconnect; server count became 3.
- Screen-photo attack: liveness failed/timed out; no attendance recorded.

## Server evidence
- Final server count after offline sync: 3 events.
- States in chronological event-time order: CHECK_IN, CHECK_OUT, CHECK_IN.
- Every event delivery_count = 1; no duplicate server record.
- Online events: server received timestamps were 247 ms and 282 ms earlier than phone event timestamps, consistent with the phone clock being about 0.25-0.28 s ahead of the laptop clock.
- Offline event: created 2026-12-15 01:51:03.099 PKT and received about 81.215 s later, preserving the original phone event timestamp.

## Limits
- Single enrolled participant (EMP-001) and a single phone for Step 1; one unknown participant (U1) for Step 2, later enrolled as EMP-002 on phone 2 for Step 3.
- Two-phone CHECK-IN round completed 2026-12-15 (server count 5, raw JSON captured), but it was not a simultaneous offline sync: phone 1's Wi-Fi stayed on in airplane mode and its event reached the server 414 ms after creation, while phone 2's queued event arrived 271,654 ms after creation. The corrected CHECK-OUT round (Wi-Fi OFF on both phones, then simultaneous sync, expected count 7) was in progress at ~14:21 PKT.
- This pilot does not validate previously reported 2,400-event, 99.37%, or 88.29% figures.

## Step 2 unknown-person test — 2026-12-15

One unenrolled participant (U1) made 5 CHECK-IN attempts with Employee ID blank.
Three attempts passed liveness and were rejected as unknown with best cosine scores
0.253, 0.272, and 0.198, all below the 0.363 threshold. Two attempts failed
liveness/timed out before recognition. No false match and no attendance event were
created; app counts remained pending 0, synced 3, conflicts 0, and the server
/events count remained 3. Only one unknown participant was available.

## Step 3 two-phone test — 2026-12-15 (CHECK-IN round)

Phone 2: vivo Y200 (V2424), Android 16. U1 enrolled as EMP-002 on phone 2;
EMP-001 remained only on phone 1 (Xiaomi 23021RAAEG, Android 15).
CHECK-IN with Employee ID blank: phone 2 matched EMP-002 (cosine 0.636),
phone 1 matched EMP-001 (cosine 0.697), liveness pass on both, conflicts 0.
Raw /events JSON captured as text: count 5, two distinct device IDs,
delivery_count 1 for every event, no duplicates.
Phone 2 event 14:01:26.026 was received 14:05:57.680 (271,654 ms later,
original timestamp preserved). Phone 1 event 14:03:10.634 was received
14:03:11.048 (414 ms later) because Wi-Fi remained on despite airplane
mode, so this round proves two-device enrollment/recognition/sync to one
server but NOT simultaneous offline synchronization. The CHECK-OUT round
with Wi-Fi OFF on both phones is the simultaneous-sync test.
