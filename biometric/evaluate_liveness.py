"""Liveness evaluation on USER-SUPPLIED live/spoof crops (e.g. NUAA layout:
<root>/live/*.jpg, <root>/spoof/*.jpg). LBP+SVM baseline, 70/30 split.
NOT run during reconstruction (no dataset supplied); fabricates nothing."""
import argparse, json, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--root", required=True)
    ap.add_argument("--out", default="results/liveness_evaluation.json")
    a = ap.parse_args()
    live_dir, spoof_dir = os.path.join(a.root, "live"), os.path.join(a.root, "spoof")
    if not (os.path.isdir(live_dir) and os.path.isdir(spoof_dir)):
        sys.exit(f"expected {live_dir} and {spoof_dir} (supply e.g. NUAA; none is bundled)")
    from biometric.liveness import LbpSvmLiveness
    def paths(d): return sorted(os.path.join(d, f) for f in os.listdir(d)
                                if f.lower().endswith((".jpg", ".jpeg", ".png")))
    live, spoof = paths(live_dir), paths(spoof_dir)
    rng = random.Random(236); rng.shuffle(live); rng.shuffle(spoof)
    def split(xs): k = int(len(xs) * 0.7); return xs[:k], xs[k:]
    live_tr, live_te = split(live); spoof_tr, spoof_te = split(spoof)
    model = LbpSvmLiveness().fit(live_tr, spoof_tr)
    def acc(xs, want): return sum(model.is_live_image(p)[0] == want for p in xs)
    result = {"dataset_root": a.root, "model": "LBP+SVM baseline",
              "train_live": len(live_tr), "train_spoof": len(spoof_tr),
              "test_live": len(live_te), "test_spoof": len(spoof_te),
              "live_correct": acc(live_te, True), "spoof_correct": acc(spoof_te, False)}
    n = len(live_te) + len(spoof_te)
    result["accuracy"] = (result["live_correct"] + result["spoof_correct"]) / n if n else None
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump(result, open(a.out, "w"), indent=2); print(json.dumps(result, indent=2))

if __name__ == "__main__":
    main()
