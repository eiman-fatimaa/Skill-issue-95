"""Camera + vibe sensor diagnostic. Run from the project folder:  python camtest.py
Prints each step as OK/FAIL. Press Ctrl+C to stop early.
"""
import os
import sys
import time
import traceback
import urllib.request

MODEL = "face_landmarker.task"
URL = ("https://storage.googleapis.com/mediapipe-models/face_landmarker/"
       "face_landmarker/float16/1/face_landmarker.task")


def step(name):
    print(f"\n== {name}")


def fail(msg):
    print("FAIL:", msg)
    traceback.print_exc()
    sys.exit(1)


step("1. import opencv")
try:
    import cv2
    print("OK opencv", cv2.__version__)
except Exception:
    fail("cannot import cv2")

step("2. import mediapipe")
try:
    import mediapipe as mp
    from mediapipe.tasks import python as mpp
    from mediapipe.tasks.python import vision
    print("OK mediapipe", getattr(mp, "__version__", "unknown"))
except Exception:
    fail("cannot import mediapipe or its tasks API (version mismatch?)")

step("3. model file")
try:
    if not os.path.exists(MODEL):
        print("downloading model (~4 MB)...")
        urllib.request.urlretrieve(URL, MODEL)
    print("OK", MODEL, os.path.getsize(MODEL), "bytes")
except Exception:
    fail("could not download the model; download it manually from the URL "
         "in this file and save it as face_landmarker.task next to camtest.py")

step("4. create face landmarker")
try:
    opts = vision.FaceLandmarkerOptions(
        base_options=mpp.BaseOptions(model_asset_path=MODEL),
        output_face_blendshapes=True,
        num_faces=1,
        running_mode=vision.RunningMode.IMAGE,
    )
    landmarker = vision.FaceLandmarker.create_from_options(opts)
    print("OK landmarker created")
except Exception:
    fail("could not create the landmarker")

step("5. open camera (index 0, DirectShow)")
cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
if not cap.isOpened():
    print("FAIL: camera did not open. Close Teams/Zoom/browser tabs using it and "
          "check Settings > Privacy & security > Camera.")
    sys.exit(1)
print("OK camera opened")

step("6. detect for 10 seconds (look at the camera, then smile)")
want = ["mouthSmileLeft", "mouthSmileRight", "cheekSquintLeft", "cheekSquintRight",
        "eyeSquintLeft", "eyeSquintRight"]
start = time.time()
frames = faces = 0
try:
    while time.time() - start < 10:
        ok, frame = cap.read()
        if not ok:
            print("no frame")
            time.sleep(0.1)
            continue
        frames += 1
        rgb = cv2.cvtColor(cv2.flip(frame, 1), cv2.COLOR_BGR2RGB)
        res = landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
        if res.face_blendshapes:
            faces += 1
            d = {b.category_name: b.score for b in res.face_blendshapes[0]}
            mouth = min(d.get("mouthSmileLeft", 0), d.get("mouthSmileRight", 0))
            eyes = (d.get("cheekSquintLeft", 0) + d.get("cheekSquintRight", 0)
                    + d.get("eyeSquintLeft", 0) + d.get("eyeSquintRight", 0)) / 4
            print(f"face  mouth={mouth:.2f}  eyes={eyes:.2f}")
        else:
            print("no face found")
        time.sleep(0.2)
except KeyboardInterrupt:
    pass
finally:
    cap.release()

print(f"\nDONE. frames={frames} faces={faces}")
if frames == 0:
    print("RESULT: camera gives no frames.")
elif faces == 0:
    print("RESULT: camera works but no face detected (lighting, mask, distance).")
else:
    print("RESULT: camera and vibe sensor work. The bug is in the app code.")