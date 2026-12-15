"""Run the Vision-Scribe laptop camera, YOLO, and speech prototype."""

import os
import threading
from typing import Any, Callable, Optional

from announcements import AnnouncementPolicy, AnnouncementQueue
from object_detection import detect_objects
from speech_output import SpeechWorkerStatus, speech_worker


CAMERA_INDEX = os.environ.get("VISION_SCRIBE_CAMERA_INDEX", "0")
MODEL_PATH = os.environ.get("VISION_SCRIBE_MODEL", "yolo11n.pt")
CONFIDENCE_THRESHOLD = 0.60
SPEECH_STARTUP_TIMEOUT_SECONDS = 15.0
SPEECH_STALL_TIMEOUT_SECONDS = 20.0
SPEECH_SHUTDOWN_TIMEOUT_SECONDS = 3.0

PRIORITY_OBJECTS = ["bottle", "dog", "car", "bus", "motorcycle", "bicycle", "person"]


def _safe_cleanup(description: str, cleanup_action: Callable[[], Any]) -> bool:
    """Run one cleanup action without preventing the remaining cleanup steps."""
    try:
        cleanup_action()
        return True
    except Exception as error:
        print(f"Cleanup warning ({description}): {error}")
        return False


def main(
    cv2_module: Optional[Any] = None,
    model_factory: Optional[Callable[[str], Any]] = None,
    engine_factory: Optional[Callable[[], Any]] = None,
) -> int:
    """Run the app; optional factories make lifecycle paths testable without hardware."""
    try:
        if cv2_module is None:
            import cv2 as cv2_module
        if model_factory is None:
            from ultralytics import YOLO

            model_factory = YOLO
    except Exception as error:
        print(f"Could not load application dependencies: {error}")
        return 1

    speech_queue = AnnouncementQueue(max_age_seconds=5.0)
    worker_status = None
    speech_thread = None
    cap = None
    exit_code = 0

    try:
        try:
            model = model_factory(MODEL_PATH)
        except Exception as error:
            raise RuntimeError(f"Could not load YOLO model '{MODEL_PATH}': {error}") from error

        worker_status = SpeechWorkerStatus()
        speech_thread = threading.Thread(
            target=speech_worker,
            args=(speech_queue, worker_status, engine_factory),
            name="vision-scribe-speech",
            daemon=True,
        )
        speech_thread.start()

        try:
            camera_index = int(CAMERA_INDEX)
            cap = cv2_module.VideoCapture(camera_index)
        except Exception as error:
            raise RuntimeError(
                f"Could not initialize camera index {CAMERA_INDEX}: {error}"
            ) from error

        if not cap.isOpened():
            raise RuntimeError(f"Could not access camera index {camera_index}")

        print("Vision-Scribe started!")
        print("Press q to quit")

        policy = AnnouncementPolicy(
            PRIORITY_OBJECTS,
            cooldown_seconds=5.0,
            grace_period_seconds=8.0,
            required_frames=3,
            max_missing_frames=2,
        )

        while True:
            worker_status.raise_if_unhealthy(
                startup_timeout_seconds=SPEECH_STARTUP_TIMEOUT_SECONDS,
                speech_timeout_seconds=SPEECH_STALL_TIMEOUT_SECONDS,
            )
            for dropped in speech_queue.drain_dropped():
                policy.mark_unqueued(dropped.object_name)

            ret, frame = cap.read()
            if not ret:
                raise RuntimeError("Failed to capture a camera frame")

            _, detected_frame, current_objects = detect_objects(
                model,
                frame,
                confidence_threshold=CONFIDENCE_THRESHOLD,
            )

            announcement = policy.update(current_objects)
            if announcement is not None:
                queue_result = speech_queue.put(announcement)
                if queue_result:
                    if queue_result.replaced is not None:
                        policy.mark_unqueued(queue_result.replaced.object_name)
                    policy.mark_queued(announcement)
                    print("Queued:", announcement.message)

            cv2_module.imshow("Vision-Scribe", detected_frame)
            if cv2_module.waitKey(1) & 0xFF == ord("q"):
                break

    except KeyboardInterrupt:
        print("Vision-Scribe interrupted.")
        exit_code = 130
    except Exception as error:
        print(f"Vision-Scribe error: {error}")
        exit_code = 1
    finally:
        if cap is not None and not _safe_cleanup("releasing camera", cap.release):
            exit_code = 1

        if not _safe_cleanup("closing OpenCV windows", cv2_module.destroyAllWindows):
            exit_code = 1

        speech_queue.close()
        if speech_thread is not None and speech_thread.ident is not None:
            speech_thread.join(timeout=SPEECH_SHUTDOWN_TIMEOUT_SECONDS)
            if speech_thread.is_alive():
                print(
                    "Speech worker did not stop within "
                    f"{SPEECH_SHUTDOWN_TIMEOUT_SECONDS:g} seconds; leaving it as a daemon thread."
                )
                exit_code = 1
            try:
                worker_status.raise_if_unhealthy(
                    startup_timeout_seconds=SPEECH_STARTUP_TIMEOUT_SECONDS,
                    speech_timeout_seconds=SPEECH_STALL_TIMEOUT_SECONDS,
                )
            except RuntimeError as error:
                print(f"Speech worker stopped with an error: {error}")
                exit_code = 1

    print("Vision-Scribe stopped.")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
