"""Announcement selection and fresh-message queueing for Vision-Scribe."""

from dataclasses import dataclass
import queue
import threading
import time
from typing import Callable, Dict, Iterable, List, Optional, Set


@dataclass(frozen=True)
class SpeechAnnouncement:
    object_name: str
    message: str
    priority: int
    created_at: float


@dataclass(frozen=True)
class QueuePutResult:
    accepted: bool
    replaced: Optional[SpeechAnnouncement] = None

    def __bool__(self) -> bool:
        return self.accepted


def select_priority_object(
    current_objects: Iterable[str],
    priority_objects: Iterable[str],
) -> Optional[str]:
    """Return the first present preferred class, or a stable alphabetical fallback."""
    objects = set(current_objects)
    for object_name in priority_objects:
        if object_name in objects:
            return object_name
    return sorted(objects)[0] if objects else None


class AnnouncementPolicy:
    """Confirm classes over time and emit at most one announcement per presence."""

    def __init__(
        self,
        priority_objects: Iterable[str],
        cooldown_seconds: float = 5.0,
        grace_period_seconds: float = 8.0,
        required_frames: int = 3,
        max_missing_frames: int = 2,
        clock: Callable[[], float] = time.monotonic,
    ):
        if cooldown_seconds < 0 or grace_period_seconds < 0:
            raise ValueError("Cooldown and grace period must be non-negative")
        if required_frames < 1 or max_missing_frames < 0:
            raise ValueError("Frame counts must be positive (misses may be zero)")

        self.priority_objects = list(priority_objects)
        self.cooldown_seconds = cooldown_seconds
        self.grace_period_seconds = grace_period_seconds
        self.required_frames = required_frames
        self.max_missing_frames = max_missing_frames
        self._clock = clock

        self.consecutive_frame_counts: Dict[str, int] = {}
        self.missing_frame_counts: Dict[str, int] = {}
        self.last_seen: Dict[str, float] = {}
        self.announced_objects: Set[str] = set()
        self.last_queued_at = float("-inf")
        self.last_queued_priority: Optional[int] = None

    def _confirm_classes(self, current_objects: Set[str]) -> Set[str]:
        for object_name in list(self.consecutive_frame_counts):
            if object_name in current_objects:
                self.consecutive_frame_counts[object_name] = min(
                    self.consecutive_frame_counts[object_name] + 1,
                    self.required_frames,
                )
                self.missing_frame_counts[object_name] = 0
            elif self.consecutive_frame_counts[object_name] >= self.required_frames:
                misses = self.missing_frame_counts.get(object_name, 0) + 1
                if misses > self.max_missing_frames:
                    del self.consecutive_frame_counts[object_name]
                    self.missing_frame_counts.pop(object_name, None)
                else:
                    self.missing_frame_counts[object_name] = misses
            else:
                # Unconfirmed classes must have uninterrupted detections.
                del self.consecutive_frame_counts[object_name]
                self.missing_frame_counts.pop(object_name, None)

        for object_name in current_objects:
            if object_name not in self.consecutive_frame_counts:
                self.consecutive_frame_counts[object_name] = 1
                self.missing_frame_counts[object_name] = 0

        return {
            object_name
            for object_name, frame_count in self.consecutive_frame_counts.items()
            if frame_count >= self.required_frames
        }

    def update(
        self,
        current_objects: Iterable[str],
        now: Optional[float] = None,
    ) -> Optional[SpeechAnnouncement]:
        """Return a new announcement when selection and cooldown rules allow it.

        Call :meth:`mark_queued` only after the announcement queue accepts the
        returned item. A new, higher-preference class can bypass the cooldown;
        this is a category preference only, not a danger assessment.
        """
        now = self._clock() if now is None else now
        current_objects = set(current_objects)

        # DIAGNOSTIC LOGGING: Current objects
        print(f"DIAGNOSTIC: Current objects: {current_objects}")

        confirmed = self._confirm_classes(current_objects)

        # DIAGNOSTIC LOGGING: Confirmation status
        print(f"DIAGNOSTIC: Confirmed classes: {confirmed}")

        for object_name in confirmed:
            self.last_seen[object_name] = now

        for object_name, last_seen_at in list(self.last_seen.items()):
            if now - last_seen_at > self.grace_period_seconds:
                self.announced_objects.discard(object_name)
                print(f"DIAGNOSTIC: Object {object_name} expired after grace period.")
                del self.last_seen[object_name]

        selected = select_priority_object(confirmed, self.priority_objects)

        # DIAGNOSTIC LOGGING: Priority selection
        print(f"DIAGNOSTIC: Selected object (priority): {selected}")

        if selected is None or selected in self.announced_objects:
            print(f"DIAGNOSTIC: Selection rejected. Is None or previously announced: {selected in self.announced_objects}")
            return None

        priority = self._priority_for(selected)
        cooldown_complete = now - self.last_queued_at >= self.cooldown_seconds
        higher_preference_change = (
            self.last_queued_priority is not None
            and priority < self.last_queued_priority
        )

        # DIAGNOSTIC LOGGING: Cooldown and Priority check
        print(f"DIAGNOSTIC: Cooldown check: {cooldown_complete} (last queued at {self.last_queued_at})")
        print(f"DIAGNOSTIC: Higher preference change: {higher_preference_change}")

        if not cooldown_complete and not higher_preference_change:
            print(f"DIAGNOSTIC: Selection blocked by cooldown or priority. Selected object: {selected}")
            return None

        announcement = SpeechAnnouncement(
            object_name=selected,
            message=f"I can see a {selected}",
            priority=priority,
            created_at=now,
        )
        return announcement
        now = self._clock() if now is None else now
        current_objects = set(current_objects)
        confirmed = self._confirm_classes(current_objects)

        for object_name in confirmed:
            self.last_seen[object_name] = now

        for object_name, last_seen_at in list(self.last_seen.items()):
            if now - last_seen_at > self.grace_period_seconds:
                del self.last_seen[object_name]
                self.announced_objects.discard(object_name)

        selected = select_priority_object(confirmed, self.priority_objects)
        if selected is None or selected in self.announced_objects:
            return None

        priority = self._priority_for(selected)
        cooldown_complete = now - self.last_queued_at >= self.cooldown_seconds
        higher_preference_change = (
            self.last_queued_priority is not None
            and priority < self.last_queued_priority
        )
        if not cooldown_complete and not higher_preference_change:
            return None

        return SpeechAnnouncement(
            object_name=selected,
            message=f"I can see a {selected}",
            priority=priority,
            created_at=now,
        )

    def mark_queued(self, announcement: SpeechAnnouncement) -> None:
        """Remember a successfully queued class until it has left the scene."""
        self.announced_objects.add(announcement.object_name)
        self.last_queued_at = announcement.created_at
        self.last_queued_priority = announcement.priority

    def mark_unqueued(self, object_name: str) -> None:
        """Allow a class to be selected again if its pending message was replaced."""
        self.announced_objects.discard(object_name)

    def _priority_for(self, object_name: str) -> int:
        try:
            return self.priority_objects.index(object_name)
        except ValueError:
            return len(self.priority_objects)


class AnnouncementQueue:
    """A one-pending-item queue that favors fresh, higher-priority speech."""

    def __init__(
        self,
        max_age_seconds: float = 5.0,
        clock: Callable[[], float] = time.monotonic,
    ):
        if max_age_seconds <= 0:
            raise ValueError("max_age_seconds must be greater than zero")
        self.max_age_seconds = max_age_seconds
        self._clock = clock
        self._condition = threading.Condition()
        self._pending: Optional[SpeechAnnouncement] = None
        self._active: Optional[SpeechAnnouncement] = None
        self._dropped: List[SpeechAnnouncement] = []
        self._closed = False

    def _is_expired(self, announcement: SpeechAnnouncement) -> bool:
        return self._clock() - announcement.created_at > self.max_age_seconds

    def put(self, announcement: SpeechAnnouncement) -> QueuePutResult:
        """Add or replace pending work without waiting for the speech worker."""
        with self._condition:
            if self._closed:
                return QueuePutResult(False)
            if self._is_expired(announcement):
                return QueuePutResult(False)

            if self._active is not None and announcement.object_name == self._active.object_name:
                return QueuePutResult(False)

            replaced = None
            if self._pending is not None and self._is_expired(self._pending):
                replaced = self._pending
                self._pending = None

            pending = self._pending
            if pending is None or announcement.object_name == pending.object_name:
                self._pending = announcement
                self._condition.notify()
                return QueuePutResult(True, replaced)

            if announcement.priority <= pending.priority:
                # Lower numbers are higher preference. Equal preference favors
                # the newer detection.
                replaced = pending
                self._pending = announcement
                self._condition.notify()
                return QueuePutResult(True, replaced)

            return QueuePutResult(False, replaced)

    def get(self) -> Optional[SpeechAnnouncement]:
        """Wait for a fresh announcement, or return None after close()."""
        with self._condition:
            while True:
                if self._closed:
                    return None
                if self._pending is None:
                    self._condition.wait()
                    continue

                announcement = self._pending
                self._pending = None
                if self._is_expired(announcement):
                    self._dropped.append(announcement)
                    continue

                self._active = announcement
                return announcement

    def get_nowait(self) -> SpeechAnnouncement:
        """Take fresh pending work without blocking; primarily useful to callers/tests."""
        with self._condition:
            if self._closed or self._pending is None:
                raise queue.Empty

            announcement = self._pending
            self._pending = None
            if self._is_expired(announcement):
                self._dropped.append(announcement)
                raise queue.Empty

            self._active = announcement
            return announcement

    def complete(self, announcement: SpeechAnnouncement) -> None:
        """Mark a taken announcement as no longer being spoken."""
        with self._condition:
            if self._active is announcement:
                self._active = None

    def drain_dropped(self) -> List[SpeechAnnouncement]:
        """Return items that expired before speaking so selection can retry them."""
        with self._condition:
            dropped = self._dropped
            self._dropped = []
            return dropped

    @property
    def pending_count(self) -> int:
        with self._condition:
            return int(self._pending is not None and not self._is_expired(self._pending))

    def close(self) -> None:
        """Drop pending speech and wake a worker blocked in get()."""
        with self._condition:
            self._closed = True
            self._pending = None
            self._condition.notify_all()
