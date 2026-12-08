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
    """Continuous, frame-by-frame gate. Every bad sample resets qualification."""
    def __init__(self, mouth: float = T_MOUTH, eyes: float = T_EYES,
                 sustain: float = 0.8, **_legacy_options) -> None:
        self.mouth_threshold, self.eyes_threshold = mouth, eyes
        self.sustain = sustain
        self.good_since: float | None = None
        self.last_frame_time = 0.0
        self.face_present = False
        self.mouth_score = 0.0
        self.eyes_score = 0.0
        self.granted = False

    @property
    def hold_elapsed(self) -> float:
        return 0.0 if self.good_since is None else max(0.0, time.monotonic() - self.good_since)

    def fail(self, now: float | None = None) -> bool:
        self.granted = False
        self.good_since = None
        self.face_present = False
        self.mouth_score = 0.0
        self.eyes_score = 0.0
        return False

    def update(self, mouth: float, eyes: float, *, face: bool, frame_time: float,
               now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        # A gap between frames breaks continuity even if the new sample is valid.
        if self.last_frame_time and frame_time - self.last_frame_time > 0.5:
            self.fail(now)
        self.last_frame_time = frame_time
        fresh = 0 <= now - frame_time <= 0.5
        self.face_present = bool(face and fresh)
        self.mouth_score = float(mouth) if self.face_present else 0.0
        self.eyes_score = float(eyes) if self.face_present else 0.0
        good = (self.face_present and self.mouth_score >= self.mouth_threshold
                and self.eyes_score >= self.eyes_threshold)
        if not good:
            self.granted = False
            self.good_since = None
            return False
        if self.good_since is None:
            self.good_since = now
        self.granted = now - self.good_since >= self.sustain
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
        self._pending_frame: Any = None
        self._blank_frame_count = 0
        self._camera_factory, self._detector = camera_factory, detector
        self.model_path = Path(model_path)
        self._model_download_attempted = False
        self.gate = GenuineVibeGate()
        self.score = 0.0
        self.quality = 0.0
        self.face_present = False
        self.last_exception_text = ""

    @property
    def available(self) -> bool:
        return self.camera_state == "CONNECTED"

    @property
    def access_granted(self) -> bool:
        return self.access_granted_at(time.monotonic())

    def access_granted_at(self, now: float) -> bool:
        if (self.camera_state != "CONNECTED" or self.latest_frame is None
                or now - self.latest_frame_time > 0.5
                or now < self.latest_frame_time):
            self.gate.fail(now)
            return False
        return self.gate.granted

    @property
    def frame_age_ms(self) -> float | None:
        if self.latest_frame is None or not self.latest_frame_time:
            return None
        return max(0.0, (time.monotonic() - self.latest_frame_time) * 1000)

    @property
    def hold_elapsed(self) -> float:
        if self.gate.good_since is None:
            return 0.0
        return max(0.0, time.monotonic() - self.gate.good_since)

    @property
    def current_state(self) -> str:
        if self.access_granted:
            return "UNLOCKED"
        return "QUALIFYING" if self.gate.good_since is not None else "LOCKED"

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
        self.latest_frame = frame
        self.latest_frame_time = timestamp
        try:
            result = detector(frame)
            mouth, eyes, face = self._blendshape_values(result)
            granted = self.gate.update(mouth, eyes, face=face, frame_time=timestamp, now=now)
            self.score, self.quality = mouth, eyes
            self.face_present = face
            self.bus.publish(SmileUpdate(mouth, eyes, "GENUINE" if granted else "NONE"))
            return granted
        except Exception as error:
            self._mark_bad_frame(error)
            return False

    def _mark_bad_frame(self, error: Exception | None = None) -> None:
        self.gate.fail()
        self.face_present = False
        self.score = self.quality = 0.0
        if error is not None:
            self.last_exception_text = f"{type(error).__name__}: {error}"
            self.bus.publish(LogLine(f"Vibe detector error: {self.last_exception_text}", "error"))
        self.bus.publish(SmileUpdate(0.0, 0.0, "NONE"))

    def _load_detector(self):
        if self._detector is not None: return self._detector
        if not self.model_path.exists():
            if self._model_download_attempted:
                raise RuntimeError("MediaPipe model is unavailable after the download attempt")
            self._model_download_attempted = True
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
        # Media Foundation tends to return live frames more reliably on Windows;
        # retain DirectShow and CAP_ANY as fallbacks for other camera drivers.
        backends = [
            getattr(cv2, "CAP_MSMF", 1400),
            getattr(cv2, "CAP_DSHOW", 700),
            getattr(cv2, "CAP_ANY", 0),
        ]
        indices = list(dict.fromkeys([self.camera_index, 0, 1, 2, 3]))
        for backend in backends:
            for index in indices:
                if self._stop.is_set(): return None
                try:
                    camera = factory(index, backend)
                    if camera.isOpened():
                        camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                        # Some Windows backends report isOpened() before their
                        # capture stream is ready. Probe briefly and reject a
                        # backend that never supplies a frame, so the next
                        # backend/device can be tried instead of looping on LOST.
                        for _ in range(10):
                            ok, frame = camera.read()
                            if ok and self._usable_frame(frame):
                                self._pending_frame = frame
                                self._blank_frame_count = 0
                                return camera
                            if self._stop.wait(0.1):
                                camera.release()
                                return None
                    camera.release()
                except Exception:
                    continue
        return None

    @staticmethod
    def _usable_frame(frame) -> bool:
        """Reject empty or entirely black frames returned by unavailable devices."""
        if frame is None or not getattr(frame, "size", 0):
            return False
        try:
            return int(frame.max()) > 1
        except (AttributeError, TypeError, ValueError):
            return False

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
        detector = None
        cv2 = None
        try:
            while not self._stop.is_set():
                stage = "setup"
                try:
                    if cv2 is None:
                        import cv2 as cv2_module
                        cv2 = cv2_module
                    if detector is None:
                        detector = self._load_detector()
                        self.bus.publish(LogLine("MediaPipe vibe detector ready."))
                    if camera is None:
                        stage = "camera_open"
                        camera = self._open_camera(cv2)
                        self._camera = camera
                        if camera is None:
                            self._set_camera_state("MISSING", "No camera. No vibes. No access.")
                            self._mark_bad_frame()
                            self._stop.wait(2.0)
                            continue
                        self._set_camera_state("CONNECTED", "Camera connected.")

                    stage = "camera_read"
                    frame = self._pending_frame
                    self._pending_frame = None
                    ok = frame is not None
                    if not ok:
                        ok, frame = camera.read()
                    if not ok or not self._usable_frame(frame):
                        self._pending_frame = None
                        self.latest_frame = None
                        self.latest_frame_time = 0.0
                        self._mark_bad_frame()
                        self._set_camera_state("LOST", "No camera. No vibes. No access.")
                        camera.release()
                        camera = self._camera = None
                        self._pending_frame = None
                        self._stop.wait(2.0)
                        continue
                    self._blank_frame_count = 0
                    frame = cv2.flip(frame, 1)
                    timestamp = time.monotonic()
                    # Keep the live preview independent from face detection so a
                    # detector hiccup cannot leave a connected camera looking blank.
                    self.latest_frame = frame
                    self.latest_frame_time = timestamp
                    if self.latest_frame_time and timestamp - self.latest_frame_time > 0.5:
                        self.gate.fail(timestamp)
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    mp = __import__("mediapipe")
                    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                    stage = "detection"
                    result = detector.detect_for_video(image, int(timestamp * 1000))
                    self.evaluate_frame(lambda _frame: result, frame, timestamp)
                    self._stop.wait(1 / 30)
                except Exception as error:
                    self._mark_bad_frame(error)
                    if stage == "camera_read":
                        self._set_camera_state("LOST", "No camera. No vibes. No access.")
                        if camera is not None:
                            try:
                                camera.release()
                            except Exception:
                                pass
                        camera = self._camera = None
                        self._pending_frame = None
                        self._stop.wait(2.0)
                    else:
                        if stage == "setup" and camera is None:
                            self._set_camera_state(
                                "MISSING", f"Vibe detector error: {type(error).__name__}")
                        self._stop.wait(0.25)
        finally:
            if camera is not None:
                try:
                    camera.release()
                except Exception:
                    pass
            if detector is not None and hasattr(detector, "close"):
                try:
                    detector.close()
                except Exception:
                    pass
