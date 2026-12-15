"""Small helpers that adapt Ultralytics results to Vision-Scribe labels."""

from typing import Any, Dict, Set, Tuple


def filter_result_by_confidence(result: Any, confidence_threshold: float = 0.60) -> Any:
    """Remove boxes below the confidence threshold, in place, and return the result."""
    if result.boxes is not None:
        accepted = result.boxes.conf >= confidence_threshold
        result.boxes = result.boxes[accepted]
    return result


def get_current_objects(result: Any, class_names: Dict[int, str]) -> Set[str]:
    """Return unique class names from the confidence-filtered result."""
    if result.boxes is None:
        return set()
    return {class_names[int(box.cls[0])] for box in result.boxes}


def detect_objects(
    model: Any,
    frame: Any,
    confidence_threshold: float = 0.60,
) -> Tuple[Any, Any, Set[str]]:
    """Run YOLO once and return its filtered result, preview, and detected labels."""
    results = model(frame, verbose=False)
    if not results:
        print("DIAGNOSTIC: YOLO returned no result for the captured frame")
        return None, None, set()

    result = filter_result_by_confidence(results[0], confidence_threshold)

    # DIAGNOSTIC LOGGING
    for box in result.boxes:
        confidence = float(box.conf[0])
        class_id = int(box.cls[0])
        class_name = result.names[class_id]
        print(f"DIAGNOSTIC: Detected - Class: {class_name}, Confidence: {confidence:.2f}, Passes Filter: {confidence >= confidence_threshold}")

    return result, result.plot(), get_current_objects(result, model.names)
