from types import SimpleNamespace
import threading

from skillissue95.bus import EventBus
from skillissue95.config import (
    MAX_CHECK_SECONDS, MIN_CHECK_SECONDS, RETRY_CHECK_SECONDS, SMILE_HOLD_SECONDS,
)
from skillissue95.vision import GenuineVibeGate, VisionWorker


class FakeCamera:
    def __init__(self, frames):
        self.frames = iter(frames)

    def read(self):
        try:
            frame = next(self.frames)
            return frame is not None, frame
        except StopIteration:
            return False, None


def face_result(mouth=0.8, eyes=0.7):
    categories = [
        SimpleNamespace(category_name="mouthSmileLeft", score=mouth),
        SimpleNamespace(category_name="mouthSmileRight", score=mouth),
        *[SimpleNamespace(category_name=name, score=eyes) for name in
          ("cheekSquintLeft", "cheekSquintRight", "eyeSquintLeft", "eyeSquintRight")],
    ]
    return SimpleNamespace(face_blendshapes=[categories])


def test_fake_camera_without_frames_fails_closed():
    camera = FakeCamera([])
    ok, frame = camera.read()
    gate = GenuineVibeGate()
    assert not ok and frame is None
    assert not gate.fail(now=1.0)


def test_vibe_check_timing_is_shared_by_the_camera_gate():
    assert MIN_CHECK_SECONDS == 1.0
    assert SMILE_HOLD_SECONDS == 0.5
    assert MAX_CHECK_SECONDS == 3.0
    assert RETRY_CHECK_SECONDS == 2.0
    assert GenuineVibeGate().sustain == SMILE_HOLD_SECONDS


def test_no_face_fails_closed():
    worker = VisionWorker(EventBus())
    assert not worker.evaluate_frame(lambda _: SimpleNamespace(face_blendshapes=[]),
                                     object(), 1.0, 1.0)


def test_mouth_high_eyes_low_stays_locked():
    gate = GenuineVibeGate()
    for tick in range(12):
        assert not gate.update(0.9, 0.05, face=True, frame_time=tick / 10,
                               now=tick / 10)


def test_mouth_uses_weaker_side_and_eye_signal_is_four_way_mean():
    worker = VisionWorker(EventBus())
    result = face_result()
    categories = result.face_blendshapes[0]
    categories[1].score = 0.2
    categories[2].score = 0.2
    categories[3].score = 0.2
    categories[4].score = 0.2
    categories[5].score = 0.2
    assert not worker.evaluate_frame(lambda _: result, object(), 1.0, 1.0)


def test_good_condition_for_less_than_half_second_stays_locked_then_unlocks():
    gate = GenuineVibeGate()
    for tick in range(5):
        assert not gate.update(0.9, 0.8, face=True, frame_time=tick / 10,
                               now=tick / 10)
    assert gate.update(0.9, 0.8, face=True, frame_time=0.5, now=0.5)


def test_good_condition_for_half_second_unlocks():
    gate = GenuineVibeGate()
    for tick in range(6):
        unlocked = gate.update(0.9, 0.8, face=True, frame_time=tick / 10,
                               now=tick / 10)
    assert unlocked


def test_grant_stays_unlocked_when_smile_drops():
    gate = GenuineVibeGate()
    for tick in range(6):
        unlocked = gate.update(0.9, 0.8, face=True, frame_time=tick / 10,
                               now=tick / 10)
    assert unlocked
    assert gate.update(0.0, 0.0, face=True, frame_time=0.6, now=0.6)
    assert gate.granted


def test_disconnect_mid_unlock_denies_immediately():
    gate = GenuineVibeGate()
    for tick in range(11):
        unlocked = gate.update(0.9, 0.8, face=True, frame_time=tick / 10,
                               now=tick / 10)
    assert unlocked
    assert not gate.fail(now=1.05)


def test_detector_exception_fails_closed():
    worker = VisionWorker(EventBus())
    for tick in range(11):
        worker.evaluate_frame(lambda _: face_result(), object(), tick / 10, tick / 10)
    assert worker.gate.granted
    assert not worker.evaluate_frame(lambda _: (_ for _ in ()).throw(RuntimeError()),
                                     object(), 1.1, 1.1)
    assert not worker.gate.granted


def test_stale_frame_fails_closed():
    gate = GenuineVibeGate()
    assert not gate.update(0.9, 0.8, face=True, frame_time=0.0, now=0.51)


def test_five_seconds_of_failed_fake_feed_can_recover_after_half_second_hold():
    worker = VisionWorker(EventBus())
    worker.camera_state = "CONNECTED"
    feed = FakeCamera([object() for _ in range(150 + 40)])
    start = 10.0

    for tick in range(150):  # 150 x 1/30 s = five seconds without a detected face.
        ok, frame = feed.read()
        assert ok
        timestamp = start + tick / 30
        worker.evaluate_frame(lambda _: SimpleNamespace(face_blendshapes=[]),
                              frame, timestamp, timestamp)
        assert not worker.access_granted_at(timestamp)

    first_good = start + 5.0
    unlocked_at = None
    for tick in range(40):
        ok, frame = feed.read()
        assert ok
        timestamp = first_good + tick / 30
        if worker.evaluate_frame(lambda _: face_result(), frame, timestamp, timestamp):
            unlocked_at = timestamp
            break
    assert unlocked_at is not None
    assert unlocked_at - first_good >= SMILE_HOLD_SECONDS
    assert worker.access_granted_at(unlocked_at)


def test_brief_bad_frame_preserves_the_continuous_hold_timer():
    gate = GenuineVibeGate()
    for tick in range(10):
        gate.update(0.9, 0.8, face=True, frame_time=tick / 30, now=tick / 30)
    assert gate.good_since is not None
    gate.update(0.9, 0.1, face=True, frame_time=10 / 30, now=10 / 30)
    assert gate.good_since == 0.0
    assert not gate.granted


def test_bad_samples_persisting_beyond_grace_reset_the_hold_timer():
    gate = GenuineVibeGate()
    gate.update(0.9, 0.8, face=True, frame_time=0.0, now=0.0)
    for tick in range(1, 12):
        gate.update(0.0, 0.0, face=True, frame_time=tick / 30, now=tick / 30)
    assert gate.good_since is None
    assert not gate.granted


def test_recovery_after_grace_starts_a_new_hold():
    gate = GenuineVibeGate()
    gate.update(0.5, 0.16, face=True, frame_time=0.0, now=0.0)
    gate.update(0.0, 0.0, face=True, frame_time=0.1, now=0.1)
    gate.update(0.5, 0.16, face=True, frame_time=0.3, now=0.3)
    assert gate.good_since == 0.3


def test_smile_with_brief_single_frame_dips_unlocks_within_one_second():
    gate = GenuineVibeGate()
    unlocked_at = None
    for tick in range(11):
        timestamp = tick / 10
        dip = tick in (2, 5)
        mouth, eyes = (0.0, 0.0) if dip else (0.5, 0.16)
        if gate.update(mouth, eyes, face=True, frame_time=timestamp, now=timestamp):
            unlocked_at = timestamp
            break
    assert unlocked_at is not None
    assert unlocked_at <= 1.0


def test_neutral_face_never_unlocks():
    gate = GenuineVibeGate()
    for tick in range(31):
        timestamp = tick / 10
        assert not gate.update(0.2, 0.05, face=True, frame_time=timestamp, now=timestamp)
    assert gate.good_since is None


def test_no_face_resets_qualification_immediately():
    gate = GenuineVibeGate()
    for tick in range(6):
        timestamp = tick / 10
        unlocked = gate.update(0.9, 0.8, face=True, frame_time=timestamp, now=timestamp)
    assert unlocked
    assert not gate.update(0.9, 0.8, face=False, frame_time=0.6, now=0.6)
    assert not gate.granted
    assert gate.good_since is None


def test_worker_stays_alive_after_detector_initialization_exception():
    worker = VisionWorker(EventBus())
    attempted = threading.Event()

    def fail_model_load():
        attempted.set()
        raise RuntimeError("synthetic detector initialization failure")

    worker._load_detector = fail_model_load
    worker.start()
    try:
        assert attempted.wait(2.0)
        assert worker._thread is not None and worker._thread.is_alive()
        assert "synthetic detector initialization failure" in worker.last_exception_text
    finally:
        worker.stop()
