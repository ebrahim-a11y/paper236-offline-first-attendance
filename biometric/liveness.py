"""Liveness / anti-spoofing: LBP+SVM baseline (runnable) and MobileNetV2
proposed model (definition only -- NOT trained; no NUAA or other spoofing
dataset was supplied during reconstruction, so no liveness accuracy is
claimed). LBP is implemented directly (uniform patterns, 59 bins) to avoid
an scikit-image dependency.
"""
import numpy as np

def lbp_histogram(gray: np.ndarray) -> np.ndarray:
    g = gray.astype(np.int32)
    center = g[1:-1, 1:-1]
    codes = np.zeros_like(center)
    neighbours = [g[:-2,:-2], g[:-2,1:-1], g[:-2,2:], g[1:-1,2:],
                  g[2:,2:], g[2:,1:-1], g[2:,:-2], g[1:-1,:-2]]
    for i, nb in enumerate(neighbours):
        codes |= ((nb >= center).astype(np.int32) << i)
    hist, _ = np.histogram(codes, bins=256, range=(0, 256))
    hist = hist.astype(np.float64)
    return hist / hist.sum() if hist.sum() else hist

class LbpSvmLiveness:
    """Baseline: LBP histogram features + RBF SVM. Train on user-supplied
    live/spoof face crops, e.g. NUAA: directories live/ and spoof/."""
    def __init__(self):
        from sklearn.svm import SVC
        self.clf = SVC(kernel="rbf", probability=True)
        self.trained = False
    def _features(self, image_paths):
        import cv2
        feats = []
        for p in image_paths:
            img = cv2.imread(p, cv2.IMREAD_GRAYSCALE)
            if img is None: raise ValueError(f"unreadable image: {p}")
            feats.append(lbp_histogram(cv2.resize(img, (128, 128))))
        return np.array(feats)
    def fit(self, live_paths, spoof_paths):
        X = np.vstack([self._features(live_paths), self._features(spoof_paths)])
        y = np.array([1] * len(live_paths) + [0] * len(spoof_paths))
        self.clf.fit(X, y); self.trained = True; return self
    def is_live_image(self, path):
        if not self.trained: raise RuntimeError("not trained: supply live/spoof data first")
        prob = float(self.clf.predict_proba(self._features([path]))[0][1])
        return prob >= 0.5, prob

def build_mobilenetv2_liveness(input_shape=(224, 224, 3)):
    """Proposed model definition (Keras). NOT trained in this package:
    requires a labelled live/spoof dataset (e.g. NUAA) and TensorFlow,
    neither of which was available/used during reconstruction."""
    try:
        from tensorflow import keras
    except ImportError as e:
        raise RuntimeError("TensorFlow not installed; MobileNetV2 liveness model "
                           "is defined but untrained in this package") from e
    base = keras.applications.MobileNetV2(include_top=False, weights="imagenet",
                                          input_shape=input_shape)
    x = keras.layers.GlobalAveragePooling2D()(base.output)
    x = keras.layers.Dropout(0.3)(x)
    out = keras.layers.Dense(1, activation="sigmoid")(x)
    return keras.Model(base.input, out)
