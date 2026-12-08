from __future__ import annotations

import os
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

from .bus import CameraStatus, EventBus, LogLine, SmileUpdate
from .config import CAMERA_INDEX

T_MOUTH = 0.55
T_EYES = 0.30
MODEL_URL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
MODEL_PATH = Path(os.getenv("LOCALAPPDATA", Path.home())) / "SkillIssue95" / "face_landmarker.task"


class GenuineVibeGate:
    """Fail-closed time gate for blendshape conditions and fresh camera frames."""
    def __init__(self, mouth: float = T_MOUTH, eyes: float = T_EYES,
                 sustain: float = 0.8, hold: float = 1.0, cooldown: float = 0.5) -> None:
        self.mouth_threshold, self.eyes_threshold = mouth, eyes
        self.sustain, self.hold, self.cooldown = sustain, hold, cooldown
        self.good_since: float | None = None
        self.last_good: float | None = None
        self.failed_at = float("-inf")
        self.granted = False

    def fail(self, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        self.granted = False
        self.good_since = None
        self.last_good = None
        self.failed_at = now
        return False

    def update(self, mouth: float, eyes: float, *, face: bool, frame_time: float,
               now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        if not face or now - frame_time > 0.5 or frame_time > now + 0.05:
            return self.fail(now)
        good = mouth >= self.mouth_threshold and eyes >= self.eyes_threshold
        # Hysteresis applies after entry; below either leave threshold cancels.
        if self.granted:
            good = mouth >= self.mouth_threshold - 0.15 and eyes >= self.eyes_threshold - 0.15
        if good:
            if self.good_since is None:
                self.good_since = now
            self.last_good = now
            if now - self.failed_at >= self.cooldown and now - self.good_since >= self.sustain:
                self.granted = True
        elif self.granted and self.last_good is not None and now - self.last_good <= self.hold:
            self.good_since = None
        else:
            self.granted = False
            self.good_since = None
        if self.granted and self.last_good is not None and now - self.last_good > self.hold:
            return self.fail(now)
        return self.granted


class VisionWorker:
    """Camera and MediaPipe run on a worker thread; access is fail-closed."""
    def __init__(self, bus: EventBus, camera_index: int = CAMERA_INDEX, *, camera_factory=None,
                 detector=None, model_path: Path = MODEL_PATH) -> None:
        self.bus, self.camera_index = bus, camera_index
        self.latest_frame: Any = None
        self.latest_frame_time = 0.0
        self.camera_state = "MISSING"
        self._status_initialized = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._camera = None
        self._camera_factory, self._detector = camera_factory, detector
        self.model_path = Path(model_path)
        self.gate = GenuineVibeGate()
        self.score = 0.0
        self.quality = 0.0

    @property
    def available(self) -> bool:
        return self.camera_state == "CONNECTED"

    @property
    def access_granted(self) -> bool:
        if self.latest_frame is None or time.monotonic() - self.latest_frame_time > 0.5:
            return False
        return self.gate.granted

    def start(self) -> None:
        if self._thread and self._thread.is_alive(): return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="skillissue-vision", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._camera is not None:
            try: self._camera.release()
            except Exception: pass
        if self._thread: self._thread.join(timeout=2)

    def _set_camera_state(self, state: str, message: str) -> None:
        if self.camera_state != state or not self._status_initialized:
            self.camera_state = state
            self._status_initialized = True
            self.bus.publish(CameraStatus(state == "CONNECTED", message, state))

    def evaluate_frame(self, detector, frame, timestamp: float, now: float | None = None) -> bool:
        """Single frame seam shared by the worker and deterministic camera tests."""
        try:
            result = detector(frame)
            mouth, eyes, face = self._blendshape_values(result)
            granted = self.gate.update(mouth, eyes, face=face, frame_time=timestamp, now=now)
            self.score, self.quality = mouth, eyes
            return granted
        except Exception:
            self.gate.fail(now)
            return False

    def _load_detector(self):
        if self._detector is not None: return self._detector
        if not self.model_path.exists():
            try:
                self.model_path.parent.mkdir(parents=True, exist_ok=True)
                temporary_model = self.model_path.with_suffix(".download")
                try:
                    urllib.request.urlretrieve(MODEL_URL, temporary_model)
                    if temporary_model.stat().st_size == 0:
                        raise RuntimeError("downloaded model is empty")
                    temporary_model.replace(self.model_path)
                finally:
                    temporary_model.unlink(missing_ok=True)
            except Exception as error:
                raise RuntimeError(f"MediaPipe model download failed: {error}") from error
        import mediapipe as mp
        options = mp.tasks.vision.FaceLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(self.model_path)),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            output_face_blendshapes=True)
        return mp.tasks.vision.FaceLandmarker.create_from_options(options)

    def _open_camera(self, cv2):
        factory = self._camera_factory or cv2.VideoCapture
        backends = [getattr(cv2, "CAP_DSHOW", 700), getattr(cv2, "CAP_ANY", 0)]
        indices = list(dict.fromkeys([self.camera_index, 0, 1, 2, 3]))
        for backend in backends:
            for index in indices:
                if self._stop.is_set(): return None
                try:
                    camera = factory(index, backend)
                    if camera.isOpened():
                        camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                        return camera
                    camera.release()
                except Exception:
                    continue
        return None

    @staticmethod
    def _blendshape_values(result) -> tuple[float, float, bool]:
        if not result.face_blendshapes: return 0.0, 0.0, False
        categories = {item.category_name: item.score for item in result.face_blendshapes[0]}
        mouth = min(categories.get("mouthSmileLeft", 0.0), categories.get("mouthSmileRight", 0.0))
        eyes = sum(categories.get(name, 0.0) for name in
                   ("cheekSquintLeft", "cheekSquintRight", "eyeSquintLeft", "eyeSquintRight")) / 4
        return mouth, eyes, True

    def _run(self) -> None:
        camera = None
        try:
            import cv2
            detector = self._load_detector()
            self.bus.publish(LogLine("MediaPipe vibe detector ready."))
            while not self._stop.is_set():
                if camera is None:
                    camera = self._open_camera(cv2)
                    self._camera = camera
                    if camera is None:
                        self._set_camera_state("MISSING", "No camera. No vibes. No access.")
                        self.gate.fail()
                        self._stop.wait(2.0)
                        continue
                    self._set_camera_state("CONNECTED", "Camera connected.")
                try:
                    ok, frame = camera.read()
                    if not ok or frame is None:
                        self.latest_frame = None
                        self.gate.fail()
                        self._set_camera_state("LOST", "No camera. No vibes. No access.")
                        camera.release(); camera = self._camera = None
                        self._stop.wait(2.0)
                        continue
                    frame = cv2.flip(frame, 1)
                    timestamp = time.monotonic()
                    self.latest_frame, self.latest_frame_time = frame, timestamp
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    mp = __import__("mediapipe")
                    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                    result = detector.detect_for_video(image, int(timestamp * 1000))
                    mouth, eyes, face = self._blendshape_values(result)
                    self.score, self.quality = mouth, eyes
                    self.gate.update(mouth, eyes, face=face, frame_time=timestamp)
                    status = "GENUINE" if self.gate.granted else "NONE"
                    self.bus.publish(SmileUpdate(mouth, eyes, status))
                except Exception as error:
                    self.latest_frame = None
                    self.gate.fail()
                    self.bus.publish(LogLine(f"Vibe detector error: {type(error).__name__}", "error"))
                    self._set_camera_state("LOST", "No camera. No vibes. No access.")
                    try: camera.release()
                    except Exception: pass
                    camera = self._camera = None
                    self._stop.wait(2.0)
        except Exception as error:
            self.gate.fail()
            self._set_camera_state("MISSING", f"Vibe detector error: {type(error).__name__}")
            self.bus.publish(LogLine(f"Vibe detector error: {error}", "error"))
        finally:
            if camera is not None:
                try: camera.release()
                except Exception: pass
