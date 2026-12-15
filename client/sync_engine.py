"""Reconstructed offline-first client sync engine (simulated client).

Each simulated client owns an independent local SQLite database (its offline
queue). Events are created locally first (offline-capable), then synced to the
FastAPI backend with retries/backoff. Hooks allow experiments to inject
ack-loss, delay, and offline/interruption periods deterministically.
This is a desktop simulation of the client logic, NOT a physical Android device.
"""
import sqlite3, threading, time, uuid as uuidlib
import httpx

SCHEMA = """
CREATE TABLE IF NOT EXISTS local_events (
  event_uuid TEXT PRIMARY KEY,
  employee_id TEXT NOT NULL,
  device_id TEXT NOT NULL,
  event_timestamp_epoch_ms INTEGER NOT NULL,
  attendance_state TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'PENDING',   -- PENDING | ACKED | CONFLICT
  attempts INTEGER NOT NULL DEFAULT 0
);
"""

class AckLost(Exception):
    """Server may have stored the event but the client never saw the ack."""

class SimulatedClient:
    def __init__(self, device_id: str, db_path: str, base_url: str,
                 clock_skew_ms: int = 0, request_delay_s: float = 0.0):
        self.device_id = device_id
        self.db_path = db_path
        self.base_url = base_url.rstrip("/")
        self.clock_skew_ms = clock_skew_ms          # simulated skew, labelled as such
        self.request_delay_s = request_delay_s
        self.online = True
        self._drop_ack_uuids: set[str] = set()      # ack-loss hook (first attempt only)
        self.stats = {"deliberate_retransmissions": 0, "ack_loss_retransmissions": 0,
                      "failed_before_storage_attempts": 0, "retry_recoveries": 0,
                      "conflicts": 0, "acks": 0, "duplicate_acks": 0}
        self._lock = threading.Lock()
        self._db = sqlite3.connect(self.db_path, timeout=30, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=NORMAL")
        self._db.executescript(SCHEMA); self._db.commit()
        self._http = httpx.Client(trust_env=False, timeout=10.0)

    # ---- offline creation -------------------------------------------------
    def create_event(self, employee_id: str, attendance_state: str = "CHECK_IN",
                     event_timestamp_epoch_ms: int | None = None,
                     event_uuid: str | None = None) -> dict:
        ts = event_timestamp_epoch_ms
        if ts is None:
            ts = int(time.time() * 1000) + self.clock_skew_ms
        ev = {"event_uuid": event_uuid or str(uuidlib.uuid4()),
              "employee_id": employee_id, "device_id": self.device_id,
              "event_timestamp_epoch_ms": int(ts), "attendance_state": attendance_state}
        with self._lock:
            self._db.execute("INSERT INTO local_events(event_uuid,employee_id,device_id,"
                      "event_timestamp_epoch_ms,attendance_state) VALUES (?,?,?,?,?)",
                      (ev["event_uuid"], ev["employee_id"], ev["device_id"],
                       ev["event_timestamp_epoch_ms"], ev["attendance_state"]))
            self._db.commit()
        return ev

    def local_events(self) -> list[dict]:
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM local_events ORDER BY event_uuid").fetchall()
        return [dict(r) for r in rows]

    def pending(self) -> list[dict]:
        return [e for e in self.local_events() if e["status"] == "PENDING"]

    # ---- fault hooks ------------------------------------------------------
    def drop_ack_for(self, event_uuids):
        """Next successful delivery of each listed UUID loses its ack once."""
        self._drop_ack_uuids.update(event_uuids)

    def set_online(self, online: bool):
        self.online = online

    # ---- sync -------------------------------------------------------------
    def _post(self, ev: dict) -> httpx.Response:
        if not self.online:
            raise httpx.ConnectError("simulated offline period", request=None)
        if self.request_delay_s:
            time.sleep(self.request_delay_s)
        payload = {k: ev[k] for k in ("event_uuid", "employee_id", "device_id",
                                       "event_timestamp_epoch_ms", "attendance_state")}
        resp = self._http.post(f"{self.base_url}/events", json=payload)
        if ev["event_uuid"] in self._drop_ack_uuids and resp.status_code in (200, 201):
            self._drop_ack_uuids.discard(ev["event_uuid"])
            raise AckLost(ev["event_uuid"])   # stored server-side, ack never processed
        return resp

    def sync(self, max_retries: int = 5, backoff_s: float = 0.05,
             deliberate_resend_uuids=()) -> dict:
        """Sync all PENDING events; optionally deliberately retransmit acked ones."""
        for ev in self.pending():
            self._sync_one(ev, max_retries, backoff_s)
        by_uuid = {e["event_uuid"]: e for e in self.local_events()}
        for u in deliberate_resend_uuids:
            if u in by_uuid:
                self.stats["deliberate_retransmissions"] += 1
                try:
                    r = self._post(by_uuid[u])
                    if r.status_code == 200 and r.json().get("duplicate"):
                        self.stats["duplicate_acks"] += 1
                except (httpx.HTTPError, AckLost):
                    self.stats["failed_before_storage_attempts"] += 1
        return dict(self.stats)

    def _sync_one(self, ev: dict, max_retries: int, backoff_s: float):
        had_failure = False
        for attempt in range(max_retries + 1):
            with self._lock:
                self._db.execute("UPDATE local_events SET attempts=attempts+1 "
                                 "WHERE event_uuid=?", (ev["event_uuid"],))
                self._db.commit()
            try:
                resp = self._post(ev)
            except AckLost:
                had_failure = True
                self.stats["ack_loss_retransmissions"] += 1  # retry that follows is ack-loss-induced
                time.sleep(backoff_s * (2 ** attempt)); continue
            except httpx.HTTPError:
                had_failure = True
                self.stats["failed_before_storage_attempts"] += 1
                time.sleep(backoff_s * (2 ** attempt)); continue
            if resp.status_code in (200, 201):
                body = resp.json()
                self.stats["acks"] += 1
                if body.get("duplicate"):
                    self.stats["duplicate_acks"] += 1
                if had_failure:
                    self.stats["retry_recoveries"] += 1
                self._set_status(ev["event_uuid"], "ACKED"); return
            if resp.status_code == 409:
                self.stats["conflicts"] += 1
                self._set_status(ev["event_uuid"], "CONFLICT"); return
            had_failure = True
            time.sleep(backoff_s * (2 ** attempt))
        # remains PENDING after exhausting retries

    def _set_status(self, event_uuid: str, status: str):
        with self._lock:
            self._db.execute("UPDATE local_events SET status=? WHERE event_uuid=?",
                             (status, event_uuid)); self._db.commit()
