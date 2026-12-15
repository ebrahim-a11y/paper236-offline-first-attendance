"""Reconstructed FastAPI backend for Paper ID 236 (offline-first attendance).

First-write-wins idempotency:
- New event_uuid: stored, HTTP 201.
- Same UUID + identical payload (employee_id, device_id,
  event_timestamp_epoch_ms, attendance_state): HTTP 200, duplicate=true,
  delivery_count incremented, stored record otherwise unchanged.
- Same UUID + different payload: HTTP 409, original preserved unchanged,
  a row is written to audit_trail.
event_timestamp_epoch_ms is stored as a SQLite INTEGER exactly as received;
server_received_at_epoch_ms is a separate column set at first storage.
"""
import hashlib, json, os, sqlite3, threading, time
from contextlib import contextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

STATES = {"CHECK_IN", "CHECK_OUT"}

class EventIn(BaseModel):
    event_uuid: str = Field(min_length=1)
    employee_id: str = Field(min_length=1)
    device_id: str = Field(min_length=1)
    event_timestamp_epoch_ms: int
    attendance_state: str

class BatchIn(BaseModel):
    events: list[EventIn]

def payload_hash(e: EventIn) -> str:
    canon = json.dumps({
        "event_uuid": e.event_uuid, "employee_id": e.employee_id,
        "device_id": e.device_id,
        "event_timestamp_epoch_ms": e.event_timestamp_epoch_ms,
        "attendance_state": e.attendance_state}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canon.encode()).hexdigest()

SCHEMA = """
CREATE TABLE IF NOT EXISTS attendance_events (
  event_uuid TEXT PRIMARY KEY,
  employee_id TEXT NOT NULL,
  device_id TEXT NOT NULL,
  event_timestamp_epoch_ms INTEGER NOT NULL,
  attendance_state TEXT NOT NULL,
  server_received_at_epoch_ms INTEGER NOT NULL,
  payload_hash TEXT NOT NULL,
  delivery_count INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS audit_trail (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_uuid TEXT NOT NULL,
  kind TEXT NOT NULL,
  stored_payload_hash TEXT,
  received_payload_hash TEXT,
  received_payload_json TEXT NOT NULL,
  received_at_epoch_ms INTEGER NOT NULL
);
"""

def create_app(db_path: str | None = None) -> FastAPI:
    db_path = db_path or os.environ.get("ATTENDANCE_DB", "attendance_server.db")
    lock = threading.Lock()
    _db = sqlite3.connect(db_path, timeout=30, check_same_thread=False)
    _db.row_factory = sqlite3.Row
    _db.execute("PRAGMA journal_mode=WAL")
    _db.execute("PRAGMA synchronous=NORMAL")
    _db.executescript(SCHEMA); _db.commit()
    @contextmanager
    def conn():
        with lock:
            yield _db; _db.commit()

    app = FastAPI(title="Paper 236 reconstructed attendance backend")

    def store_one(e: EventIn):
        """Return (status_code, body_dict)."""
        if e.attendance_state not in STATES:
            return 422, {"detail": f"attendance_state must be one of {sorted(STATES)}"}
        h = payload_hash(e)
        now_ms = int(time.time() * 1000)
        with conn() as c:
            row = c.execute("SELECT * FROM attendance_events WHERE event_uuid=?",
                            (e.event_uuid,)).fetchone()
            if row is None:
                c.execute("INSERT INTO attendance_events VALUES (?,?,?,?,?,?,?,1)",
                          (e.event_uuid, e.employee_id, e.device_id,
                           e.event_timestamp_epoch_ms, e.attendance_state, now_ms, h))
                return 201, {"event_uuid": e.event_uuid, "stored": True,
                             "duplicate": False, "delivery_count": 1,
                             "server_received_at_epoch_ms": now_ms}
            if row["payload_hash"] == h:
                c.execute("UPDATE attendance_events SET delivery_count=delivery_count+1 "
                          "WHERE event_uuid=?", (e.event_uuid,))
                return 200, {"event_uuid": e.event_uuid, "stored": True,
                             "duplicate": True,
                             "delivery_count": row["delivery_count"] + 1,
                             "server_received_at_epoch_ms": row["server_received_at_epoch_ms"]}
            c.execute("INSERT INTO audit_trail(event_uuid,kind,stored_payload_hash,"
                      "received_payload_hash,received_payload_json,received_at_epoch_ms) "
                      "VALUES (?,?,?,?,?,?)",
                      (e.event_uuid, "PAYLOAD_CONFLICT", row["payload_hash"], h,
                       e.model_dump_json(), now_ms))
            return 409, {"event_uuid": e.event_uuid, "stored": False,
                         "duplicate": False, "conflict": True,
                         "detail": "event_uuid already exists with a different payload; "
                                   "original preserved (first-write-wins)"}

    @app.get("/health")
    def health():
        with conn() as c:
            n = c.execute("SELECT COUNT(*) FROM attendance_events").fetchone()[0]
        return {"status": "ok", "stored_events": n}

    @app.post("/events")
    def post_event(e: EventIn):
        code, body = store_one(e)
        return JSONResponse(status_code=code, content=body)

    @app.post("/events/batch")
    def post_batch(b: BatchIn):
        results = []
        for e in b.events:
            code, body = store_one(e)
            results.append({"status_code": code, **body})
        return {"results": results}

    @app.get("/events")
    def get_events(limit: int = 100000, offset: int = 0):
        with conn() as c:
            rows = c.execute("SELECT * FROM attendance_events ORDER BY event_uuid "
                             "LIMIT ? OFFSET ?", (limit, offset)).fetchall()
        return {"events": [dict(r) for r in rows], "count": len(rows)}

    @app.get("/audit")
    def get_audit():
        with conn() as c:
            rows = c.execute("SELECT * FROM audit_trail ORDER BY id").fetchall()
        return {"audit": [dict(r) for r in rows], "count": len(rows)}

    return app

app = create_app() if os.environ.get("ATTENDANCE_DB") else None

if __name__ == "__main__":
    import uvicorn
    # HOST defaults to 0.0.0.0 so a physical phone on the same Wi-Fi can
    # reach the backend during local testing (set HOST=127.0.0.1 to restrict
    # to this machine). Local-network testing only; no auth/TLS is provided.
    uvicorn.run(create_app(os.environ.get("ATTENDANCE_DB", "attendance_server.db")),
                host=os.environ.get("HOST", "0.0.0.0"),
                port=int(os.environ.get("PORT", "8000")), access_log=False)
