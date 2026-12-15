"""Independent field-by-field local-vs-server verification.

Compares every local event against the server record with the same UUID on
employee_id, device_id, event_timestamp_epoch_ms and attendance_state.
Classifies each UUID as correct / missing (local only) / unexpected
(server only) / duplicated (UUID appears >1 time server-side) / altered
(field mismatch). Writes JSON + CSV reports. Usable as a library or CLI:

  python -m verification.verify_records --local client1.db client2.db \
      --server-url http://127.0.0.1:8000 --out-prefix results/verify
  # or --server-db server.db instead of --server-url
"""
import argparse, csv, json, sqlite3, sys
from collections import Counter

FIELDS = ("employee_id", "device_id", "event_timestamp_epoch_ms", "attendance_state")

def load_local(db_paths) -> list[dict]:
    out = []
    for p in db_paths:
        c = sqlite3.connect(p); c.row_factory = sqlite3.Row
        out += [dict(r) for r in c.execute("SELECT * FROM local_events")]
        c.close()
    return out

def load_server_db(db_path) -> list[dict]:
    c = sqlite3.connect(db_path); c.row_factory = sqlite3.Row
    rows = [dict(r) for r in c.execute("SELECT * FROM attendance_events")]
    c.close(); return rows

def load_server_url(base_url) -> list[dict]:
    import httpx
    return httpx.get(f"{base_url.rstrip('/')}/events", trust_env=False, timeout=30).json()["events"]

def verify(local: list[dict], server: list[dict]) -> dict:
    server_counts = Counter(e["event_uuid"] for e in server)
    server_by_uuid = {e["event_uuid"]: e for e in server}
    local_uuids = {e["event_uuid"] for e in local}
    rows, summary = [], Counter()
    identity_mismatch = timestamp_mismatch = 0
    for ev in local:
        u = ev["event_uuid"]; srv = server_by_uuid.get(u)
        if srv is None:
            status, diffs = "missing", []
        elif server_counts[u] > 1:
            status, diffs = "duplicated", []
        else:
            diffs = [f for f in FIELDS if ev[f] != srv[f]]
            status = "altered" if diffs else "correct"
            if "employee_id" in diffs or "device_id" in diffs:
                identity_mismatch += 1
            if "event_timestamp_epoch_ms" in diffs:
                timestamp_mismatch += 1
        summary[status] += 1
        rows.append({"event_uuid": u, "status": status,
                     "differing_fields": ";".join(diffs),
                     "local_employee_id": ev["employee_id"],
                     "server_employee_id": srv["employee_id"] if srv else "",
                     "local_device_id": ev["device_id"],
                     "server_device_id": srv["device_id"] if srv else "",
                     "local_event_timestamp_epoch_ms": ev["event_timestamp_epoch_ms"],
                     "server_event_timestamp_epoch_ms": srv["event_timestamp_epoch_ms"] if srv else "",
                     "local_attendance_state": ev["attendance_state"],
                     "server_attendance_state": srv["attendance_state"] if srv else ""})
    for u, srv in server_by_uuid.items():
        if u not in local_uuids:
            summary["unexpected"] += 1
            rows.append({"event_uuid": u, "status": "unexpected", "differing_fields": "",
                         "local_employee_id": "", "server_employee_id": srv["employee_id"],
                         "local_device_id": "", "server_device_id": srv["device_id"],
                         "local_event_timestamp_epoch_ms": "",
                         "server_event_timestamp_epoch_ms": srv["event_timestamp_epoch_ms"],
                         "local_attendance_state": "",
                         "server_attendance_state": srv["attendance_state"]})
    return {"summary": {"generated_local": len(local), "stored_server": len(server),
                        "correct": summary["correct"], "missing": summary["missing"],
                        "unexpected": summary["unexpected"],
                        "duplicated": summary["duplicated"], "altered": summary["altered"],
                        "identity_mismatches": identity_mismatch,
                        "timestamp_mismatches": timestamp_mismatch},
            "rows": rows}

def write_reports(report: dict, out_prefix: str):
    with open(f"{out_prefix}.json", "w") as f:
        json.dump(report, f, indent=2)
    with open(f"{out_prefix}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(report["rows"][0].keys()) if report["rows"]
                           else ["event_uuid", "status"])
        w.writeheader(); w.writerows(report["rows"])

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", nargs="+", required=True)
    ap.add_argument("--server-url"); ap.add_argument("--server-db")
    ap.add_argument("--out-prefix", default="verification_report")
    a = ap.parse_args(argv)
    server = load_server_url(a.server_url) if a.server_url else load_server_db(a.server_db)
    report = verify(load_local(a.local), server)
    write_reports(report, a.out_prefix)
    print(json.dumps(report["summary"], indent=2))
    return 0 if report["summary"]["missing"] == report["summary"]["altered"] == 0 else 1

if __name__ == "__main__":
    sys.exit(main())
