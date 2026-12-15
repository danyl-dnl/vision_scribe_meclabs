import cv2
import easyocr
from typing import Optional, List, Tuple
import time

# Configuration
OCR_CONFIDENCE_THRESHOLD = 0.5
OCR_INTERVAL_SECONDS = 1.5

# Initialize the OCR reader (CPU only for maximum compatibility)
# This initialization can be time-consuming and should only run once.
try:
    # Attempt to initialize reader with English and Chinese (as per previous test)
    OCR_READER = easyocr.Reader(['en', 'ch_sim'], gpu=False)
    print("DIAGNOSTIC: EasyOCR reader initialized successfully (CPU mode).")
except Exception as e:
    OCR_READER = None
    print(f"DIAGNOSTIC: Failed to initialize EasyOCR reader: {e}")

def extract_text_from_frame(frame: np.ndarray) -> List[Tuple[str, float, List[int]]]:
    """
    Performs OCR on the given OpenCV frame.

    Args:
        frame: The input image as a numpy array (OpenCV format).

    Returns:
        A list of tuples: (text, confidence, bounding_box_coords).
    """
    if OCR_READER is None:
        return []

    try:
        # The result format is: [bbox, text, confidence]
        results = OCR_READER.readtext(frame, detail=1)

        extracted_data = []
        for result in results:
            # result[0] is bbox, result[1] is text, result[2] is confidence
            bbox = result[0]
            text = result[1]
            confidence = result[2]

            # Filter by confidence threshold
            if confidence >= OCR_CONFIDENCE_THRESHOLD:
                extracted_data.append((text, confidence, bbox))

        return extracted_data
    except Exception as e:
        print(f"DIAGNOSTIC: OCR execution failed: {e}")
        return []

def normalize_text(text: str) -> str:
    """Basic normalization: lowercase and strip extra whitespace."""
    return text.lower().strip()

def get_text_features(text: str) -> str:
    """Creates a consistent, comparable feature string (e.g., lowercased, stripped)."""
    return normalize_text(text)

# Note: Bounding box coordinate conversion from EasyOCR format (4 points)
# to a simpler representation for comparison is left to the calling module (yolo_camera.py)
# to keep text_reader.py focused on text extraction.
