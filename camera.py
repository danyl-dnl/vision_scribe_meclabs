"""Standalone OpenCV camera preview for checking the selected webcam."""

import os
from typing import Any, Optional


CAMERA_INDEX = os.environ.get("VISION_SCRIBE_CAMERA_INDEX", "1")


def main(cv2_module: Optional[Any] = None) -> int:
    if cv2_module is None:
        try:
            import cv2 as cv2_module
        except Exception as error:
            print(f"Could not load OpenCV: {error}")
            return 1

    cap = None
    exit_code = 0
    try:
        camera_index = int(CAMERA_INDEX)
        cap = cv2_module.VideoCapture(camera_index)
        if not cap.isOpened():
            raise RuntimeError(f"Could not access camera index {camera_index}")

        cap.set(cv2_module.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2_module.CAP_PROP_FRAME_HEIGHT, 480)

        print("Camera started successfully!")
        print("Click the camera window and press 'q' to quit.")

        while True:
            ret, frame = cap.read()
            if not ret:
                raise RuntimeError("Failed to capture a camera frame")

            cv2_module.imshow("Vision-Scribe Camera", frame)
            key = cv2_module.waitKey(30) & 0xFF
            if key == ord("q") or cv2_module.getWindowProperty(
                "Vision-Scribe Camera", cv2_module.WND_PROP_VISIBLE
            ) < 1:
                break

    except KeyboardInterrupt:
        print("Camera preview interrupted.")
        exit_code = 130
    except Exception as error:
        print(f"Camera preview error: {error}")
        exit_code = 1
    finally:
        if cap is not None:
            try:
                cap.release()
            except Exception as error:
                print(f"Cleanup warning (releasing camera): {error}")
                exit_code = 1
        try:
            cv2_module.destroyAllWindows()
        except Exception as error:
            print(f"Cleanup warning (closing OpenCV windows): {error}")
            exit_code = 1

    print("Camera closed.")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
