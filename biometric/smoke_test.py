"""Genuine smoke test on SYNTHETIC NON-BIOMETRIC images only.
Generates noise/gradient images (no faces), runs YuNet detection (expect:
no faces) and the LBP feature extractor, and checks cosine matching on
synthetic vectors. This validates code paths and model loading ONLY;
it is not a biometric accuracy result."""
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def main(out="results/biometric_smoke_test.json"):
    import cv2
    from biometric.pipeline import YuNetDetector, SFaceExtractor
    from biometric.liveness import lbp_histogram
    from biometric.matching import identify
    rng = np.random.default_rng(236)
    det = YuNetDetector(); ext = SFaceExtractor()  # model files must be downloaded first
    faces_per_image = []
    for i in range(5):
        img = rng.integers(0, 256, (240, 320, 3), dtype=np.uint8)  # synthetic noise, no face
        faces_per_image.append(len(det.detect(img)))
    grad = np.tile(np.linspace(0, 255, 128, dtype=np.uint8), (128, 1))
    hist = lbp_histogram(grad)
    gallery = {"SYNTH-A": rng.normal(size=128), "SYNTH-B": rng.normal(size=128)}
    pred, score = identify(gallery["SYNTH-A"].copy(), gallery, threshold=0.363)
    result = {"kind": "synthetic non-biometric smoke test (code-path validation only)",
              "opencv_version": cv2.__version__,
              "yunet_faces_on_5_noise_images": faces_per_image,
              "sface_model_loaded": ext is not None,
              "lbp_histogram_bins": int(len(hist)), "lbp_histogram_sum": float(hist.sum()),
              "synthetic_self_match": pred, "synthetic_self_match_score": score}
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(result, open(out, "w"), indent=2); print(json.dumps(result, indent=2))
    return result

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "results/biometric_smoke_test.json")
