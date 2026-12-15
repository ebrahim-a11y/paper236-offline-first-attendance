"""Concurrent multi-client experiment with SIMULATED clients.

Configs: 2, 3, 5, 10 simulated clients, each with an independent local
SQLite DB, distinct device_id and event UUIDs, overlapping employee IDs
(shared pool), simultaneous sync via threads. Injected faults per config:
- offline period: clients create all events offline, first sync attempt
  while offline (failed-before-storage), then reconnect;
- ack-loss: ~10% of events lose their first ack after server storage,
  forcing an ack-loss retransmission;
- deliberate retransmission: ~10% of acked events resent on purpose;
- delayed requests: small per-request delay on alternating clients.
All attendance events are SYNTHETIC. Clients are simulated on desktop,
not physical Android devices.
"""
import csv, json, os, random, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from client.sync_engine import SimulatedClient
from experiments.harness import Server
from verification.verify_records import load_local, load_server_url, verify, write_reports

CONFIGS = [(2, 200), (3, 200), (5, 150), (10, 100)]  # (clients, events per client)
EMPLOYEE_POOL = [f"EMP-{i:03d}" for i in range(50)]   # overlapping across clients
BASE_TS = 1_767_225_600_000  # fixed synthetic base epoch-ms

def run_config(n_clients, per_client, results_dir, seed=236):
    rng = random.Random(seed + n_clients)
    with Server() as server:
        clients, deliberate = [], []
        for ci in range(n_clients):
            c = SimulatedClient(device_id=f"SIM-DEVICE-{ci:02d}",
                                db_path=os.path.join(server.dir, f"client{ci}.db"),
                                base_url=server.base_url,
                                request_delay_s=0.002 if ci % 2 else 0.0)
            uuids = []
            for i in range(per_client):
                ev = c.create_event(
                    employee_id=rng.choice(EMPLOYEE_POOL),
                    attendance_state="CHECK_IN" if i % 2 == 0 else "CHECK_OUT",
                    event_timestamp_epoch_ms=BASE_TS + ci * 1000 + i * 137)
                uuids.append(ev["event_uuid"])
            c.drop_ack_for(uuids[::10])            # ~10% ack-loss
            deliberate.append(uuids[5::10])         # ~10% deliberate resend
            c.set_online(False)                    # offline period / interruption
            clients.append(c)
        t0 = time.time()
        # Phase 1: sync attempt while offline (network interruption)
        ts = [threading.Thread(target=c.sync,
                                kwargs={"max_retries": 1, "backoff_s": 0.005})
              for c in clients]
        for t_ in ts: t_.start()
        for t_ in ts: t_.join()
        offline_pending = sum(len(c.pending()) for c in clients)
        # Phase 2: reconnect, simultaneous sync
        for c in clients:
            c.set_online(True)
        threads = [threading.Thread(target=c.sync,
                                     kwargs={"deliberate_resend_uuids": d})
                   for c, d in zip(clients, deliberate)]
        for t in threads: t.start()
        for t in threads: t.join()
        duration = time.time() - t0
        server_events = load_server_url(server.base_url)
        report = verify(load_local([c.db_path for c in clients]), server_events)
        os.makedirs(results_dir, exist_ok=True)
        write_reports(report, os.path.join(results_dir, f"verify_{n_clients}clients"))
        agg = {k: sum(c.stats[k] for c in clients) for k in clients[0].stats}
        s = report["summary"]
        result = {
            "config": f"{n_clients}_simulated_clients",
            "simulated_clients": n_clients, "events_per_client": per_client,
            "generated": s["generated_local"], "stored": s["stored_server"],
            "correct": s["correct"], "missing": s["missing"],
            "unexpected": s["unexpected"], "duplicates_in_db": s["duplicated"],
            "altered": s["altered"], "identity_mismatches": s["identity_mismatches"],
            "timestamp_mismatches": s["timestamp_mismatches"],
            "conflicts": agg["conflicts"],
            "pending_after_offline_phase": offline_pending,
            "pending_after_sync": sum(len(c.pending()) for c in clients),
            "duration_s": round(duration, 3),
            "retransmission_classification": {
                "deliberate": agg["deliberate_retransmissions"],
                "ack_loss_induced": agg["ack_loss_retransmissions"],
                "failed_before_storage_attempts": agg["failed_before_storage_attempts"],
                "fault_induced_total": agg["ack_loss_retransmissions"] + agg["failed_before_storage_attempts"]},
            "retry_recoveries": agg["retry_recoveries"],
            "duplicate_acks": agg["duplicate_acks"],
            "note": "SIMULATED desktop clients, SYNTHETIC events; not physical Android devices",
        }
        return result

def main(results_dir="results"):
    results = [run_config(n, per, results_dir) for n, per in CONFIGS]
    os.makedirs(results_dir, exist_ok=True)
    with open(os.path.join(results_dir, "concurrent_clients.json"), "w") as f:
        json.dump(results, f, indent=2)
    flat = [{k: (json.dumps(v) if isinstance(v, dict) else v) for k, v in r.items()}
            for r in results]
    with open(os.path.join(results_dir, "concurrent_clients.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(flat[0].keys())); w.writeheader(); w.writerows(flat)
    for r in results:
        print(json.dumps(r))
    return results

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "results")
