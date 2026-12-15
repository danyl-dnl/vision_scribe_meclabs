import unittest

from object_detection import detect_objects


class FakeBox:
    def __init__(self, class_id, confidence):
        self.cls = [class_id]
        self.conf = [confidence]


class FakeConfidence:
    def __init__(self, values):
        self.values = values

    def __ge__(self, threshold):
        return [value >= threshold for value in self.values]


class FakeBoxes:
    def __init__(self, detections):
        self.detections = list(detections)
        self.conf = FakeConfidence([confidence for _class_id, confidence in self.detections])

    def __getitem__(self, mask):
        return FakeBoxes(
            detection
            for detection, accepted in zip(self.detections, mask)
            if accepted
        )

    def __iter__(self):
        return iter(
            FakeBox(class_id, confidence)
            for class_id, confidence in self.detections
        )


class FakeResult:
    def __init__(self, detections):
        self.boxes = FakeBoxes(detections)
        self.names = FakeModel.names

    def plot(self):
        return "annotated"


class FakeModel:
    names = {0: "person", 1: "chair"}

    def __init__(self, result):
        self.result = result
        self.verbose_argument = None

    def __call__(self, _frame, verbose):
        self.verbose_argument = verbose
        return [self.result]


class ObjectDetectionTests(unittest.TestCase):
    def test_detection_filters_low_confidence_boxes_for_labels_and_preview(self):
        result = FakeResult([(0, 0.59), (1, 0.60), (1, 0.91)])
        model = FakeModel(result)
        filtered, preview, objects = detect_objects(model, "frame", confidence_threshold=0.60)
        self.assertIs(filtered, result)
        self.assertEqual(preview, "annotated")
        self.assertEqual(objects, {"chair"})
        self.assertEqual(len(list(filtered.boxes)), 2)
        self.assertFalse(model.verbose_argument)

    def test_empty_result_list_is_reported(self):
        class EmptyModel:
            names = {}

            def __call__(self, _frame, verbose):
                return []

        filtered, preview, objects = detect_objects(EmptyModel(), "frame")
        self.assertIsNone(filtered)
        self.assertIsNone(preview)
        self.assertEqual(objects, set())


if __name__ == "__main__":
    unittest.main()
