import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from biometric.matching import cosine_similarity, identify

def test_cosine_and_unknown_rejection():
    gallery = {"EMP-001": np.array([1.0, 0.0]), "EMP-002": np.array([0.0, 1.0])}
    assert cosine_similarity(np.array([1.0, 0.0]), np.array([1.0, 0.0])) == 1.0
    assert identify(np.array([0.99, 0.01]), gallery, threshold=0.5)[0] == "EMP-001"
    # Orthogonal-ish probe below threshold -> unknown (None)
    assert identify(np.array([0.6, 0.8]), gallery, threshold=0.9)[0] is None
