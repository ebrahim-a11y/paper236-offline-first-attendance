"""Download official OpenCV Zoo YuNet + SFace models (not redistributed here).
URLs: github.com/opencv/opencv_zoo (models/face_detection_yunet,
models/face_recognition_sface). SHA-256 of the copies fetched during the
reconstruction run is recorded in results/ENVIRONMENT.md."""
import os, urllib.request
MODELS = {
 "face_detection_yunet_2023mar.onnx":
  "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
 "face_recognition_sface_2021dec.onnx":
  "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx"}
if __name__ == "__main__":
    os.makedirs("biometric/models", exist_ok=True)
    for name, url in MODELS.items():
        dest = os.path.join("biometric/models", name)
        print("downloading", url, "->", dest)
        urllib.request.urlretrieve(url, dest)
