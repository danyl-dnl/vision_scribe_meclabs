"""Background pyttsx3 worker and speech health monitoring."""

import threading
import time
from typing import Callable, Optional

from announcements import AnnouncementQueue, SpeechAnnouncement


class SpeechWorkerStatus:
    """Share speech-worker readiness, progress, and failure with the camera loop."""

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self.started_at = clock()
        self.ready_at: Optional[float] = None
        self.speaking_since: Optional[float] = None
        self.failure: Optional[BaseException] = None

    def mark_ready(self) -> None:
        with self._lock:
            self.ready_at = self._clock()

    def mark_speaking(self) -> None:
        with self._lock:
            self.speaking_since = self._clock()

    def mark_idle(self) -> None:
        with self._lock:
            self.speaking_since = None

    def mark_failed(self, error: BaseException) -> None:
        with self._lock:
            if self.failure is None:
                self.failure = error

    def raise_if_unhealthy(
        self,
        startup_timeout_seconds: float,
        speech_timeout_seconds: float,
        now: Optional[float] = None,
    ) -> None:
        now = self._clock() if now is None else now
        with self._lock:
            if self.failure is not None:
                raise RuntimeError("Speech worker failed") from self.failure
            if self.ready_at is None and now - self.started_at > startup_timeout_seconds:
                raise RuntimeError("Speech engine initialization timed out")
            if (
                self.speaking_since is not None
                and now - self.speaking_since > speech_timeout_seconds
            ):
                raise RuntimeError("Speech output appears stalled")


def speech_worker(
    announcement_queue: AnnouncementQueue,
    worker_status: SpeechWorkerStatus,
    engine_factory: Optional[Callable[[], object]] = None,
) -> None:
    """Speak fresh queued announcements; report failures without killing the app."""
    engine = None
    try:
        if engine_factory is None:
            import pyttsx3

            engine_factory = pyttsx3.init

        engine = engine_factory()
        engine.setProperty("rate", 150)
        worker_status.mark_ready()

        while True:
            announcement = announcement_queue.get()
            if announcement is None:
                break

            worker_status.mark_speaking()
            try:
                print("Speaking:", announcement.message)
                engine.say(announcement.message)
                engine.runAndWait()
            finally:
                announcement_queue.complete(announcement)
                worker_status.mark_idle()
    except Exception as error:
        worker_status.mark_failed(error)
    finally:
        if engine is not None:
            try:
                engine.stop()
            except Exception as error:
                worker_status.mark_failed(error)
