import unittest

from yolo_camera import main


class FakeCapture:
    def __init__(self, opened=True, reads=None):
        self.opened = opened
        self.reads = list(reads or [(True, "frame")])
        self.release_count = 0

    def isOpened(self):
        return self.opened

    def read(self):
        if not self.reads:
            return False, None
        value = self.reads.pop(0)
        if isinstance(value, BaseException):
            raise value
        return value

    def release(self):
        self.release_count += 1


class FakeCV2:
    def __init__(self, capture):
        self.capture = capture
        self.video_capture_indices = []
        self.destroyed = False
        self.frames_shown = 0

    def VideoCapture(self, index):
        self.video_capture_indices.append(index)
        return self.capture

    def imshow(self, _title, _frame):
        self.frames_shown += 1

    def waitKey(self, _delay):
        return ord("q")

    def destroyAllWindows(self):
        self.destroyed = True


class FakeEmptyConfidence:
    def __ge__(self, _threshold):
        return []

class FakeEmptyBoxes:
    conf = FakeEmptyConfidence()

    def __getitem__(self, _mask):
        return self

    def __iter__(self):
        return iter(())


class FakeResult:
    boxes = FakeEmptyBoxes()
    names = {}

    def plot(self):
        return "annotated frame"


class FakeModel:
    names = {}

    def __call__(self, _frame, verbose=False):
        return [FakeResult()]


class FakeEngine:
    def setProperty(self, _name, _value):
        pass

    def say(self, _text):
        pass

    def runAndWait(self):
        pass

    def stop(self):
        pass


def engine_factory():
    return FakeEngine()


class ApplicationLifecycleTests(unittest.TestCase):
    def test_normal_quit_releases_camera_and_closes_windows(self):
        capture = FakeCapture()
        cv2 = FakeCV2(capture)
        result = main(cv2, lambda _path: FakeModel(), engine_factory)
        self.assertEqual(result, 0)
        self.assertEqual(capture.release_count, 1)
        self.assertTrue(cv2.destroyed)
        self.assertEqual(cv2.frames_shown, 1)

    def test_model_loading_failure_is_reported_and_windows_are_closed(self):
        capture = FakeCapture()
        cv2 = FakeCV2(capture)

        def fail_to_load(_path):
            raise OSError("missing model")

        result = main(cv2, fail_to_load, engine_factory)
        self.assertEqual(result, 1)
        self.assertEqual(cv2.video_capture_indices, [])
        self.assertTrue(cv2.destroyed)
        self.assertEqual(capture.release_count, 0)

    def test_camera_open_failure_releases_camera_and_worker(self):
        capture = FakeCapture(opened=False)
        cv2 = FakeCV2(capture)
        result = main(cv2, lambda _path: FakeModel(), engine_factory)
        self.assertEqual(result, 1)
        self.assertEqual(capture.release_count, 1)
        self.assertTrue(cv2.destroyed)

    def test_camera_read_failure_cleans_up(self):
        capture = FakeCapture(reads=[(False, None)])
        cv2 = FakeCV2(capture)
        result = main(cv2, lambda _path: FakeModel(), engine_factory)
        self.assertEqual(result, 1)
        self.assertEqual(capture.release_count, 1)
        self.assertTrue(cv2.destroyed)

    def test_keyboard_interrupt_cleans_up_and_returns_interrupt_status(self):
        capture = FakeCapture(reads=[KeyboardInterrupt()])
        cv2 = FakeCV2(capture)
        result = main(cv2, lambda _path: FakeModel(), engine_factory)
        self.assertEqual(result, 130)
        self.assertEqual(capture.release_count, 1)
        self.assertTrue(cv2.destroyed)

    def test_speech_engine_initialization_failure_is_reported(self):
        capture = FakeCapture()
        cv2 = FakeCV2(capture)

        def fail_to_initialize():
            raise OSError("audio backend unavailable")

        result = main(cv2, lambda _path: FakeModel(), fail_to_initialize)
        self.assertEqual(result, 1)
        self.assertEqual(capture.release_count, 1)
        self.assertTrue(cv2.destroyed)


if __name__ == "__main__":
    unittest.main()
