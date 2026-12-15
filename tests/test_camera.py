import unittest

from camera import main


class FakeCapture:
    def __init__(self, opened=True, reads=None):
        self.opened = opened
        self.reads = list(reads or [(True, "frame")])
        self.released = False
        self.properties = {}

    def isOpened(self):
        return self.opened

    def set(self, name, value):
        self.properties[name] = value

    def read(self):
        value = self.reads.pop(0)
        if isinstance(value, BaseException):
            raise value
        return value

    def release(self):
        self.released = True


class FakeCV2:
    CAP_PROP_FRAME_WIDTH = 3
    CAP_PROP_FRAME_HEIGHT = 4
    WND_PROP_VISIBLE = 5

    def __init__(self, capture):
        self.capture = capture
        self.destroyed = False

    def VideoCapture(self, _index):
        return self.capture

    def imshow(self, _title, _frame):
        pass

    def waitKey(self, _delay):
        return ord("q")

    def getWindowProperty(self, _title, _property):
        return 1

    def destroyAllWindows(self):
        self.destroyed = True


class CameraPreviewTests(unittest.TestCase):
    def test_normal_quit_releases_camera_and_window(self):
        capture = FakeCapture()
        cv2 = FakeCV2(capture)
        self.assertEqual(main(cv2), 0)
        self.assertTrue(capture.released)
        self.assertTrue(cv2.destroyed)
        self.assertEqual(capture.properties[cv2.CAP_PROP_FRAME_WIDTH], 640)

    def test_camera_initialization_failure_still_closes_windows(self):
        capture = FakeCapture(opened=False)
        cv2 = FakeCV2(capture)
        self.assertEqual(main(cv2), 1)
        self.assertTrue(capture.released)
        self.assertTrue(cv2.destroyed)


if __name__ == "__main__":
    unittest.main()
