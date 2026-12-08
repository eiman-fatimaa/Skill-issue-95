from skillissue95.bus import EventBus
from skillissue95.vision import SmileHysteresis, VisionWorker


def test_smile_hysteresis_holds_and_releases_without_flicker() -> None:
    detector = SmileHysteresis(enter=0.55, leave=0.40, hold=1.0)
    for tick in range(10):
        detector.update(1.0, 0.9, now=tick * 0.1)
    assert detector.smiling
    detector.update(0.0, 0.0, now=1.0)
    assert detector.smiling
    for tick in range(12, 24):
        detector.update(0.0, 0.0, now=tick * 0.1)
    assert not detector.smiling


def test_calibration_updates_thresholds_only_with_distinct_samples() -> None:
    vision = VisionWorker(EventBus())
    vision._neutral_samples = [0.1, 0.12, 0.08]
    vision._smile_samples = [0.8, 0.82, 0.78]
    assert vision.finish_calibration()
    assert vision.hysteresis.enter > 0.5

    skipped = VisionWorker(EventBus())
    assert not skipped.finish_calibration()
    assert skipped.hysteresis.enter == 0.55
