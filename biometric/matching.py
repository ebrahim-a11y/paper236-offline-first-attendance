"""Embedding matching: cosine similarity + unknown-rejection threshold."""
import numpy as np

def cosine_similarity(a, b) -> float:
    a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    return float(a @ b / denom) if denom else 0.0

def identify(probe, gallery: dict, threshold: float = 0.363):
    """Return (employee_id or None if unknown, best_score).
    Default 0.363 is the OpenCV Zoo SFace cosine threshold; it must be
    re-validated on the deployment population before operational use."""
    best_id, best = None, -1.0
    for emp, emb in gallery.items():
        s = cosine_similarity(probe, emb)
        if s > best:
            best_id, best = emp, s
    return (best_id if best >= threshold else None), best
