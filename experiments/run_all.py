"""Run all experiments; writes results/*.json + *.csv from actual runs."""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from experiments import concurrent_clients, conflict_tests, timestamp_tests

def main(results_dir="results"):
    os.makedirs(results_dir, exist_ok=True)
    t0 = time.time()
    summary = {"concurrent_clients": concurrent_clients.main(results_dir),
               "conflict_tests": conflict_tests.main(results_dir),
               "timestamp_tests": timestamp_tests.main(results_dir),
               "total_duration_s": round(time.time() - t0, 3)}
    with open(os.path.join(results_dir, "run_all_summary.json"), "w") as f:
        json.dump(summary, f, indent=2)
    print(f"ALL EXPERIMENTS DONE in {summary['total_duration_s']}s -> {results_dir}/")
    return summary

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "results")
