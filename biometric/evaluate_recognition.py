"""Recognition evaluation on a USER-SUPPLIED dataset (e.g. LFW).

Expected layout: <root>/<person_id>/*.jpg (at least 2 images per person).
Protocol: first image per person = gallery enrollment; remaining images =
probes. Reports rank-1 identification accuracy and unknown-rejection
behaviour at the chosen threshold. This script was NOT run on LFW during
reconstruction (no dataset supplied); it fabricates nothing -- with no
dataset it exits with an explanatory error.

  python -m biometric.evaluate_recognition --root /path/to/lfw --threshold 0.363
"""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--root", required=True)
    ap.add_argument("--threshold", type=float, default=0.363)
    ap.add_argument("--out", default="results/recognition_evaluation.json")
    a = ap.parse_args()
    if not os.path.isdir(a.root):
        sys.exit(f"dataset root not found: {a.root} (supply e.g. an LFW copy; none is bundled)")
    import cv2
    from biometric.pipeline import YuNetDetector, SFaceExtractor
    from biometric.matching import identify
    det, ext = YuNetDetector(), SFaceExtractor()
    def embed_first(path):
        img = cv2.imread(path)
        faces = det.detect(img) if img is not None else []
        return ext.embed(img, faces[0]) if faces else None
    gallery, probes = {}, []
    for person in sorted(os.listdir(a.root)):
        pdir = os.path.join(a.root, person)
        if not os.path.isdir(pdir): continue
        imgs = sorted(f for f in os.listdir(pdir)
                      if f.lower().endswith((".jpg", ".jpeg", ".png")))
        if len(imgs) < 2: continue
        emb = embed_first(os.path.join(pdir, imgs[0]))
        if emb is None: continue
        gallery[person] = emb
        probes += [(person, os.path.join(pdir, f)) for f in imgs[1:]]
    correct = unknown = wrong = no_face = 0
    for person, path in probes:
        emb = embed_first(path)
        if emb is None: no_face += 1; continue
        pred, _ = identify(emb, gallery, a.threshold)
        if pred is None: unknown += 1
        elif pred == person: correct += 1
        else: wrong += 1
    n = len(probes)
    result = {"dataset_root": a.root, "persons_enrolled": len(gallery), "probes": n,
              "threshold": a.threshold, "correct": correct, "wrong_identity": wrong,
              "rejected_unknown": unknown, "no_face_detected": no_face,
              "rank1_accuracy": correct / n if n else None}
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump(result, open(a.out, "w"), indent=2); print(json.dumps(result, indent=2))

if __name__ == "__main__":
    main()
