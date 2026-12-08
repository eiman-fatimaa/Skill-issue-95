from __future__ import annotations

import threading
import time
from typing import Any

from .bus import CameraStatus, EventBus, LogLine, SmileUpdate
from .config import CAMERA_INDEX


class SmileHysteresis:
    def __init__(self, enter: float = 0.55, leave: float = 0.40, hold: float = 1.0) -> None:
        self.enter, self.leave, self.hold = enter, leave, hold
        self.score = 0.0
        self.quality = 0.0
        self.smiling = False
        self.last_good = 0.0

    def update(self, score: float, quality: float, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        self.score = 0.3 * score + 0.7 * self.score
        self.quality = 0.3 * quality + 0.7 * self.quality
        if self.score >= self.enter:
            self.smiling = True
            self.last_good = now
        elif self.score < self.leave and now - self.last_good > self.hold:
            self.smiling = False
        return self.smiling


class VisionWorker:
    """Captures and scores frames off-thread; preview frames stay in memory only."""

    def __init__(self, bus: EventBus, camera_index: int = CAMERA_INDEX) -> None:
        self.bus = bus
        self.camera_index = camera_index
        self.latest_frame: Any = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._camera = None
        self._available = False
        self.hysteresis = SmileHysteresis()
        self._ema_mouth = 0.0
        self._calibration_lock = threading.Lock()
        self._calibration_phase: str | None = None
        self._neutral_samples: list[float] = []
        self._smile_samples: list[float] = []

    @property
    def available(self) -> bool:
        return self._available

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="skillissue-vision", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._camera is not None:
            self._camera.release()
        if self._thread:
            self._thread.join(timeout=2)

    def set_calibration_phase(self, phase: str | None) -> None:
        if phase not in {None, "neutral", "smile"}:
            raise ValueError("Calibration phase must be neutral, smile, or None.")
        with self._calibration_lock:
            self._calibration_phase = phase

    def finish_calibration(self) -> bool:
        with self._calibration_lock:
            self._calibration_phase = None
            if not self._neutral_samples or not self._smile_samples:
                self.bus.publish(LogLine("Vibe calibration skipped; default thresholds retained."))
                return False
            neutral = sum(self._neutral_samples) / len(self._neutral_samples)
            smile = sum(self._smile_samples) / len(self._smile_samples)
            difference = smile - neutral
            if difference < 0.05:
                self.bus.publish(LogLine("Vibe calibration inconclusive; default thresholds retained.",
                                         "warning"))
                return False
            enter = max(0.35, min(0.85, neutral + difference * 0.65))
            self.hysteresis.enter = enter
            self.hysteresis.leave = max(0.2, enter - 0.15)
            self.bus.publish(LogLine("Vibe thresholds calibrated for this session."))
            return True

    def _run(self) -> None:
        try:
            import cv2
            camera = cv2.VideoCapture(self.camera_index)
            self._camera = camera
            if not camera.isOpened():
                camera.release()
                self.bus.publish(CameraStatus(False, "Camera not found; vibes unverified."))
                return
            self._available = True
            face_cascade = cv2.CascadeClassifier(
                cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
            )
            smile_cascade = cv2.CascadeClassifier(
                cv2.data.haarcascades + "haarcascade_smile.xml"
            )
            eye_cascade = cv2.CascadeClassifier(
                cv2.data.haarcascades + "haarcascade_eye_tree_eyeglasses.xml"
            )
            self.bus.publish(CameraStatus(True, "Camera active; frames stay on this device."))
            while not self._stop.is_set():
                ok, frame = camera.read()
                if not ok:
                    self.bus.publish(CameraStatus(False, "Camera feed stopped; lock disabled."))
                    self._available = False
                    break
                frame = cv2.flip(frame, 1)
                self.latest_frame = frame
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                faces = face_cascade.detectMultiScale(gray, 1.2, 5, minSize=(80, 80))
                mouth, eye_signal = 0.0, 0.0
                face_box = None
                if len(faces):
                    x, y, w, h = max(faces, key=lambda rect: rect[2] * rect[3])
                    face_box = (int(x), int(y), int(w), int(h))
                    lower = gray[y + int(h * 0.45):y + h, x:x + w]
                    smiles = smile_cascade.detectMultiScale(lower, 1.7, 18, minSize=(25, 12))
                    if len(smiles):
                        mouth = min(1.0, max(0.25, max(sw / max(1, w) for _, _, sw, _ in smiles)))
                    upper = gray[y:y + int(h * 0.62), x:x + w]
                    eyes = eye_cascade.detectMultiScale(upper, 1.1, 5, minSize=(12, 12))
                    eye_signal = 0.75 if len(eyes) >= 2 else (0.25 if len(eyes) == 1 else 0.0)
                self._ema_mouth = 0.3 * mouth + 0.7 * self._ema_mouth
                quality = 0.65 * self._ema_mouth + 0.35 * eye_signal
                with self._calibration_lock:
                    if self._calibration_phase == "neutral":
                        self._neutral_samples.append(self._ema_mouth)
                    elif self._calibration_phase == "smile":
                        self._smile_samples.append(self._ema_mouth)
                    genuine = self._ema_mouth > self.hysteresis.enter and eye_signal >= 0.75
                    fake = self._ema_mouth > self.hysteresis.enter and not genuine
                    smiling = self.hysteresis.update(self._ema_mouth, quality)
                status = "GENUINE" if smiling and genuine else "FAKE" if smiling and fake else "NONE"
                if face_box:
                    x, y, w, h = face_box
                    cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 128, 0), 2)
                self.bus.publish(SmileUpdate(self.hysteresis.score, quality, status))
                self._stop.wait(1 / 24)
            camera.release()
        except Exception as error:
            self._available = False
            self.bus.publish(CameraStatus(False, f"Camera unavailable ({type(error).__name__}); lock disabled."))
