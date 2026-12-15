import uuid
import pytest
from fastapi.testclient import TestClient
from backend.app import create_app

@pytest.fixture()
def client(tmp_path):
    return TestClient(create_app(str(tmp_path / "srv.db")))

def ev(**kw):
    base = {"event_uuid": str(uuid.uuid4()), "employee_id": "EMP-001",
            "device_id": "SIM-DEVICE-00", "event_timestamp_epoch_ms": 1767225600123,
            "attendance_state": "CHECK_IN"}
    return {**base, **kw}

def test_health(client):
    r = client.get("/health"); assert r.status_code == 200 and r.json()["status"] == "ok"

def test_create_and_exact_timestamp(client):
    e = ev(); r = client.post("/events", json=e)
    assert r.status_code == 201 and r.json()["duplicate"] is False
    got = client.get("/events").json()["events"][0]
    assert got["event_timestamp_epoch_ms"] == 1767225600123
    assert got["server_received_at_epoch_ms"] != got["event_timestamp_epoch_ms"]
    assert got["delivery_count"] == 1 and len(got["payload_hash"]) == 64

def test_identical_retransmission_idempotent(client):
    e = ev(); client.post("/events", json=e)
    r = client.post("/events", json=e)
    assert r.status_code == 200 and r.json()["duplicate"] is True
    events = client.get("/events").json()["events"]
    assert len(events) == 1 and events[0]["delivery_count"] == 2

@pytest.mark.parametrize("change", [
    {"employee_id": "EMP-999"}, {"device_id": "SIM-DEVICE-99"},
    {"event_timestamp_epoch_ms": 1767225600124}, {"attendance_state": "CHECK_OUT"}])
def test_conflicting_payload_409_original_preserved_audit(client, change):
    e = ev(); client.post("/events", json=e)
    r = client.post("/events", json={**e, **change})
    assert r.status_code == 409
    got = client.get("/events").json()["events"][0]
    for k in ("employee_id", "device_id", "event_timestamp_epoch_ms", "attendance_state"):
        assert got[k] == e[k]
    assert got["delivery_count"] == 1
    audit = client.get("/audit").json()
    assert audit["count"] == 1 and audit["audit"][0]["kind"] == "PAYLOAD_CONFLICT"

def test_batch_mixed(client):
    e1, e2 = ev(), ev()
    client.post("/events", json=e1)
    r = client.post("/events/batch", json={"events": [e1, e2, {**e2, "employee_id": "X"}]})
    codes = [x["status_code"] for x in r.json()["results"]]
    assert codes == [200, 201, 409]

def test_invalid_state_rejected(client):
    assert client.post("/events", json=ev(attendance_state="LATE")).status_code == 422
