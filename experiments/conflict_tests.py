"""Conflict / idempotency experiment against a real server subprocess."""
import csv, json, os, sys, threading, uuid
import httpx
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from experiments.harness import Server

BASE = {"employee_id": "EMP-001", "device_id": "SIM-DEVICE-00",
        "event_timestamp_epoch_ms": 1_767_225_600_123, "attendance_state": "CHECK_IN"}

def main(results_dir="results"):
    rows = []
    with Server() as s:
        def post(ev):
            r = httpx.post(f"{s.base_url}/events", trust_env=False, json=ev, timeout=10)
            return r.status_code, r.json()
        def stored(u):
            evs = httpx.get(f"{s.base_url}/events", trust_env=False, timeout=10).json()["events"]
            return next((e for e in evs if e["event_uuid"] == u), None)
        def case(name, mutate):
            u = str(uuid.uuid4()); orig = {"event_uuid": u, **BASE}
            c1, _ = post(orig)
            changed = mutate(dict(orig))
            c2, body2 = post(changed)
            after = stored(u)
            preserved = all(after[k] == orig[k] for k in BASE)
            rows.append({"case": name, "first_status": c1, "second_status": c2,
                         "duplicate_flag": body2.get("duplicate"),
                         "delivery_count_after": after["delivery_count"],
                         "original_preserved": preserved})
        case("identical_retransmission", lambda e: e)
        case("changed_employee", lambda e: {**e, "employee_id": "EMP-999"})
        case("changed_timestamp", lambda e: {**e, "event_timestamp_epoch_ms": e["event_timestamp_epoch_ms"] + 1})
        case("changed_device", lambda e: {**e, "device_id": "SIM-DEVICE-99"})
        case("changed_state", lambda e: {**e, "attendance_state": "CHECK_OUT"})
        # Concurrent conflicting submissions for one fresh UUID
        u = str(uuid.uuid4())
        variants = [{"event_uuid": u, **BASE, "employee_id": f"EMP-{i:03d}"} for i in range(8)]
        codes = []
        def worker(ev): codes.append(post(ev)[0])
        ts = [threading.Thread(target=worker, args=(v,)) for v in variants]
        for t in ts: t.start()
        for t in ts: t.join()
        after = stored(u)
        audit = httpx.get(f"{s.base_url}/audit", trust_env=False, timeout=10).json()
        rows.append({"case": "concurrent_conflicting_8way", "first_status": sorted(codes)[0],
                     "second_status": sorted(codes)[-1],
                     "status_codes": sorted(codes),
                     "winners_201": codes.count(201), "conflicts_409": codes.count(409),
                     "delivery_count_after": after["delivery_count"],
                     "original_preserved": after["employee_id"] in {v["employee_id"] for v in variants},
                     "audit_rows_total": audit["count"]})
        audit_total = audit["count"]
    result = {"cases": rows, "audit_rows_total": audit_total,
              "policy": "first-write-wins; identical -> 200 duplicate; different -> 409 + audit row"}
    os.makedirs(results_dir, exist_ok=True)
    with open(os.path.join(results_dir, "conflict_tests.json"), "w") as f:
        json.dump(result, f, indent=2)
    keys = sorted({k for r in rows for k in r})
    with open(os.path.join(results_dir, "conflict_tests.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader()
        for r in rows: w.writerow({k: json.dumps(v) if isinstance(v, list) else v for k, v in r.items()})
    print(json.dumps(result, indent=2))
    return result

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "results")
