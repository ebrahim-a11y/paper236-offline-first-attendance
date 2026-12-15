"""Timestamp integrity experiment.

- exact epoch-ms preservation (integer round-trip, incl. odd ms values)
- server_received_at_epoch_ms stored separately from event time
- delayed / out-of-order delivery does not alter event timestamps
- variable-precision string ordering pitfall demonstration
- SIMULATED clock skew between clients (labelled simulated; skew is an
  injected offset, so preserved timestamps differ from true time by design)
"""
import csv, json, os, sys, time, uuid
import httpx
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from client.sync_engine import SimulatedClient
from experiments.harness import Server

def main(results_dir="results"):
    out = {}
    with Server() as s:
        # 1. Exact preservation over 200 synthetic events with varied ms
        sent = {}
        base = 1_767_225_600_000
        for i in range(200):
            ts = base + i * 999 + (i % 7)
            ev = {"event_uuid": str(uuid.uuid4()), "employee_id": "EMP-001",
                  "device_id": "SIM-DEVICE-00", "event_timestamp_epoch_ms": ts,
                  "attendance_state": "CHECK_IN"}
            sent[ev["event_uuid"]] = ts
            httpx.post(f"{s.base_url}/events", trust_env=False, json=ev, timeout=10)
        stored = {e["event_uuid"]: e for e in
                  httpx.get(f"{s.base_url}/events", trust_env=False, timeout=10).json()["events"]}
        mism = sum(1 for u, ts in sent.items() if stored[u]["event_timestamp_epoch_ms"] != ts)
        max_dev = max(abs(stored[u]["event_timestamp_epoch_ms"] - ts) for u, ts in sent.items())
        out["exact_preservation"] = {"events": len(sent), "mismatches": mism,
                                     "max_deviation_ms": max_dev}
        # 2. Server arrival separate (event time far in the past)
        e0 = next(iter(stored.values()))
        out["server_arrival_separate"] = {
            "example_event_timestamp_epoch_ms": e0["event_timestamp_epoch_ms"],
            "example_server_received_at_epoch_ms": e0["server_received_at_epoch_ms"],
            "separate_columns": e0["event_timestamp_epoch_ms"] != e0["server_received_at_epoch_ms"]}
        # 3. Out-of-order / delayed delivery: create 50, deliver reversed with delay
        c = SimulatedClient("SIM-DEVICE-OOO", os.path.join(s.dir, "ooo.db"), s.base_url)
        evs = [c.create_event("EMP-002", event_timestamp_epoch_ms=base + i * 1000)
               for i in range(50)]
        for ev in reversed(evs):
            time.sleep(0.001)
            httpx.post(f"{s.base_url}/events", trust_env=False, json=ev, timeout=10)
        stored = {e["event_uuid"]: e for e in
                  httpx.get(f"{s.base_url}/events", trust_env=False, timeout=10).json()["events"]}
        ooo_mism = sum(1 for ev in evs
                       if stored[ev["event_uuid"]]["event_timestamp_epoch_ms"]
                       != ev["event_timestamp_epoch_ms"])
        out["out_of_order_delayed"] = {"events": 50, "mismatches": ooo_mism,
                                       "delivery_order": "reversed, 1ms apart"}
        # 4. Variable-precision string ordering pitfall
        stamps = ["2026-12-11T09:00:00.5Z", "2026-12-11T09:00:00.45Z",
                  "2026-12-11T09:00:00.450Z", "2026-12-11T09:00:01Z"]
        lex = sorted(stamps)
        chrono = sorted(stamps, key=lambda x: (x[:19], float("0" + x[19:-1]) if len(x) > 20 else 0.0))
        out["string_ordering_pitfall"] = {
            "input": stamps, "lexicographic_order": lex, "chronological_order": chrono,
            "lexicographic_is_chronological": lex == chrono,
            "note": "variable precision breaks lexicographic ordering (e.g. '.450Z' sorts before '.45Z' although they are the same instant); "
                    "integer epoch-ms avoids this class of error"}
        # 5. Simulated clock skew: client A +5min, client B -3min (injected offsets)
        skews = {"SIM-DEVICE-SKEW-A": 300_000, "SIM-DEVICE-SKEW-B": -180_000}
        skew_rows = {}
        for dev, skew in skews.items():
            cl = SimulatedClient(dev, os.path.join(s.dir, dev + ".db"), s.base_url,
                                 clock_skew_ms=skew)
            made = [cl.create_event("EMP-003") for _ in range(20)]
            cl.sync()
            stored = {e["event_uuid"]: e for e in
                      httpx.get(f"{s.base_url}/events", trust_env=False, timeout=10).json()["events"]}
            preserved = all(stored[m["event_uuid"]]["event_timestamp_epoch_ms"]
                            == m["event_timestamp_epoch_ms"] for m in made)
            skew_rows[dev] = {"simulated_skew_ms": skew, "events": 20,
                              "stored_equals_client_timestamp": preserved,
                              "note": "server preserves the (skewed) client timestamp exactly; "
                                      "skew itself is not corrected by design"}
        out["simulated_clock_skew"] = skew_rows
    os.makedirs(results_dir, exist_ok=True)
    with open(os.path.join(results_dir, "timestamp_tests.json"), "w") as f:
        json.dump(out, f, indent=2)
    with open(os.path.join(results_dir, "timestamp_tests.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["test", "detail"])
        for k, v in out.items(): w.writerow([k, json.dumps(v)])
    print(json.dumps(out, indent=2))
    return out

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "results")
