# Vision-Scribe

Vision-Scribe is an experimental, laptop-based assistive vision project. Its objective is to explore how webcam object detection and spoken labels can make selected visual information more accessible. The current application uses OpenCV, YOLO11n, and `pyttsx3`.

> **Safety:** Vision-Scribe reports object categories only. It does not estimate distance, direction, movement, path clearance, or collision risk. It is not a navigation or obstacle-avoidance device and must not replace a white cane, guide dog, or other established mobility aid.

## Current status

The application includes camera capture, YOLO inference and confidence filtering, multi-frame object confirmation, priority-based announcement selection, cooldown and repeat suppression, a bounded expiring speech queue, background text-to-speech, and diagnostic logging. The current automated tests use fakes and do not verify a live camera, model inference on a live scene, or speech playback. Bottle announcements still need manual verification.

OCR is pending. `text_reader.py` is retained as the planned integration point; OCR is not integrated into the camera-to-speech application. `main.py` is an empty placeholder.

The development environment is Python 3.12 on macOS. Windows and Linux behavior has not been validated. See [VISION_SCRIBE_PROJECT_REPORT.md](VISION_SCRIBE_PROJECT_REPORT.md) for the separately recorded, historical validation notes; they were not repeated as part of this cleanup.

## Architecture

```text
Camera → yolo_camera.py → object_detection.py → announcements.py
                                               → speech queue → speech_output.py
```

The speech queue is implemented in `announcements.py` as `AnnouncementQueue`; there is no separate `speech_queue.py` file.

| File or folder | Purpose |
|---|---|
| `camera.py` | Standalone OpenCV camera preview and camera check. |
| `yolo_camera.py` | Camera loop, application lifecycle, and component wiring. |
| `object_detection.py` | YOLO inference, confidence filtering, labels, and annotated preview. |
| `announcements.py` | Object confirmation, priority selection, cooldowns, repeat suppression, and speech queue. |
| `speech_output.py` | Background `pyttsx3` worker and worker health checks. |
| `speech_test.py` | Standalone speech output check. |
| `text_reader.py` | Planned OCR integration point; not integrated into the application. |
| `main.py` | Empty placeholder. |
| `tests/` | Hardware-free tests using Python's standard `unittest` framework. |
| `requirements.txt` | Runtime dependencies for the application and retained OCR module. |

## Prerequisites

- Python 3.12 (the local environment was created for Python 3.12).
- A webcam for camera runs.
- YOLO11n model weights in `yolo11n.pt` at the project root, or a path set with `VISION_SCRIBE_MODEL`.
- An operating-system speech backend supported by `pyttsx3`.

The model weights are local and excluded from Git. Obtain compatible YOLO11n weights from the Ultralytics model distribution or use an existing local copy. Ultralytics may also download weights automatically when given a recognized model name, which requires network access.

## Install

From the project root, create and activate an environment. To use the preserved local Python 3.12 environment:

macOS / Linux:

```bash
source venv312/bin/activate
python -m pip install -r requirements.txt
```

To create a fresh environment instead:

```bash
python3.12 -m venv venv312
source venv312/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Windows PowerShell:

```powershell
py -3.12 -m venv venv312
.\venv312\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

The dependency versions are pinned to the versions installed in the existing Python 3.12 environment at cleanup time. `pyttsx3` may need a platform-specific speech backend.

## Run

Set `VISION_SCRIBE_CAMERA_INDEX` if the webcam is not at the default index `1`. The preview commands each run as a separate program and stay open until you press `q` in the camera window.

```bash
export VISION_SCRIBE_CAMERA_INDEX=0
python camera.py        # standalone camera check
python yolo_camera.py   # YOLO detection and speech application
python speech_test.py   # standalone speech check
```

For PowerShell, set the camera index with `$env:VISION_SCRIBE_CAMERA_INDEX = "0"`. Set the model path with `VISION_SCRIBE_MODEL` if the weights are stored outside the project directory.

## Announcement behavior

- Detection confidence threshold: `0.60`.
- A class is confirmed after three consecutive filtered frames; up to two missed frames are tolerated.
- Preference order: `person`, `car`, `bus`, `motorcycle`, `bicycle`, `dog`, then alphabetical fallback. This is a category preference, not a danger ranking.
- The usual announcement cooldown is five seconds. A newly confirmed class with higher preference can bypass the cooldown.
- A class is suppressed from repeating until it has been absent for more than eight seconds.
- At most one announcement waits in the queue, in addition to any message currently being spoken. Pending announcements expire after five seconds.
- The speech worker runs in a background daemon thread. Its startup, utterance, and shutdown timeouts are managed by the current implementation.

These are the current project settings; they are prototype values, not safety guarantees.

## Tests

Run the hardware-free test suite:

```bash
python -m unittest discover -s tests -v
```

Passing tests do not verify camera access, downloaded model weights, live object detection, or the operating-system speech backend.

## Future work

- Integrate and verify OCR through `text_reader.py`.
- Manually verify bottle announcement behavior and run an end-to-end camera and speech check.
- Evaluate performance and camera conditions on the development machine.
- Consider external camera integration and wearable hardware only after the laptop prototype is validated.
- Record platform-specific setup and compatibility results.
