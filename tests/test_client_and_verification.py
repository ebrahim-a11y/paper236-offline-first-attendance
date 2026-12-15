import os, sys, threading
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from client.sync_engine import SimulatedClient
from experiments.harness import Server
from verification.verify_records import load_local, load_server_url, verify

def test_offline_queue_then_sync_with_ack_loss(tmp_path):
    with Server(str(tmp_path)) as s:
        c = SimulatedClient("SIM-DEVICE-00", str(tmp_path / "c.db"), s.base_url)
        uuids = [c.create_event(f"EMP-{i:03d}")["event_uuid"] for i in range(30)]
        c.drop_ack_for(uuids[::10])
        c.set_online(False); c.sync(max_retries=1, backoff_s=0.01)
        assert len(c.pending()) == 30
        c.set_online(True); stats = c.sync(deliberate_resend_uuids=uuids[5::10])
        assert len(c.pending()) == 0
        assert stats["ack_loss_retransmissions"] == 3
        assert stats["deliberate_retransmissions"] == 3
        assert stats["failed_before_storage_attempts"] >= 30
        report = verify(load_local([c.db_path]), load_server_url(s.base_url))["summary"]
        assert report == {**report, "correct": 30, "missing": 0, "duplicated": 0,
                          "altered": 0, "unexpected": 0}

def test_verification_detects_missing_altered_unexpected():
    local = [{"event_uuid": "a", "employee_id": "E1", "device_id": "D1",
              "event_timestamp_epoch_ms": 100, "attendance_state": "CHECK_IN"},
             {"event_uuid": "b", "employee_id": "E2", "device_id": "D1",
              "event_timestamp_epoch_ms": 200, "attendance_state": "CHECK_IN"},
             {"event_uuid": "c", "employee_id": "E3", "device_id": "D1",
              "event_timestamp_epoch_ms": 300, "attendance_state": "CHECK_IN"}]
    server = [{**local[0]}, {**local[1], "event_timestamp_epoch_ms": 201},
              {"event_uuid": "z", "employee_id": "E9", "device_id": "D9",
               "event_timestamp_epoch_ms": 900, "attendance_state": "CHECK_OUT"}]
    s = verify(local, server)["summary"]
    assert (s["correct"], s["altered"], s["missing"], s["unexpected"],
            s["timestamp_mismatches"]) == (1, 1, 1, 1, 1)

def test_concurrent_clients_small(tmp_path):
    with Server(str(tmp_path)) as s:
        clients = []
        for i in range(3):
            c = SimulatedClient(f"SIM-DEVICE-{i:02d}", str(tmp_path / f"c{i}.db"), s.base_url)
            for j in range(40):
                c.create_event(f"EMP-{j % 10:03d}",
                               event_timestamp_epoch_ms=1767225600000 + j)
            clients.append(c)
        ts = [threading.Thread(target=c.sync) for c in clients]
        for t in ts: t.start()
        for t in ts: t.join()
        report = verify(load_local([c.db_path for c in clients]),
                        load_server_url(s.base_url))["summary"]
        assert report["generated_local"] == report["stored_server"] == report["correct"] == 120
        assert report["missing"] == report["duplicated"] == report["altered"] == 0
