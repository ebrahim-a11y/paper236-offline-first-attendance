"""Desktop biometric pipeline interfaces + YuNet/SFace implementation.

Interfaces (FaceDetector, EmbeddingExtractor, LivenessChecker) mirror the
Android app's interfaces so the desktop evaluation and the on-device app
share contracts. YuNetDetector/SFaceExtractor use OpenCV's official Zoo
models; download them with biometric/download_models.py (models are not
redistributed in this package). No LFW/NUAA results are claimed here:
evaluation scripts require user-supplied datasets (see evaluate_*.py).
"""
from abc import ABC, abstractmethod
import numpy as np

class FaceDetector(ABC):
    @abstractmethod
    def detect(self, image_bgr) -> list[dict]:
        """Return [{'bbox':(x,y,w,h),'landmarks':[(x,y)x5],'score':float}]"""

class EmbeddingExtractor(ABC):
    @abstractmethod
    def embed(self, image_bgr, face: dict) -> np.ndarray: ...

class LivenessChecker(ABC):
    @abstractmethod
    def is_live(self, image_bgr, face: dict) -> tuple[bool, float]: ...

class YuNetDetector(FaceDetector):
    def __init__(self, model_path="biometric/models/face_detection_yunet_2023mar.onnx",
                 score_threshold=0.9):
        import cv2
        self._cv2 = cv2
        self.det = cv2.FaceDetectorYN.create(model_path, "", (320, 320),
                                             score_threshold=score_threshold)
    def detect(self, image_bgr):
        h, w = image_bgr.shape[:2]
        self.det.setInputSize((w, h))
        _, faces = self.det.detect(image_bgr)
        out = []
        if faces is not None:
            for f in faces:
                out.append({"bbox": tuple(float(v) for v in f[:4]),
                            "landmarks": [(float(f[4+2*i]), float(f[5+2*i])) for i in range(5)],
                            "score": float(f[14]), "raw": f})
        return out

class SFaceExtractor(EmbeddingExtractor):
    def __init__(self, model_path="biometric/models/face_recognition_sface_2021dec.onnx"):
        import cv2
        self._cv2 = cv2
        self.rec = cv2.FaceRecognizerSF.create(model_path, "")
    def embed(self, image_bgr, face):
        aligned = self.rec.alignCrop(image_bgr, face["raw"])
        return self.rec.feature(aligned).flatten().astype(np.float64)
