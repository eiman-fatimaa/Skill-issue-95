from types import SimpleNamespace

from skillissue95.bus import EventBus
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


def test_no_face_fails_closed():
    worker = VisionWorker(EventBus())
    assert not worker.evaluate_frame(lambda _: SimpleNamespace(face_blendshapes=[]),
                                     object(), 1.0, 1.0)


def test_mouth_high_eyes_low_stays_locked():
    gate = GenuineVibeGate()
    for tick in range(12):
        assert not gate.update(0.9, 0.1, face=True, frame_time=tick / 10,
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


def test_good_condition_for_half_second_stays_locked():
    gate = GenuineVibeGate()
    for tick in range(6):
        assert not gate.update(0.9, 0.8, face=True, frame_time=tick / 10,
                               now=tick / 10)


def test_good_condition_for_one_second_unlocks():
    gate = GenuineVibeGate()
    for tick in range(11):
        unlocked = gate.update(0.9, 0.8, face=True, frame_time=tick / 10,
                               now=tick / 10)
    assert unlocked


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
