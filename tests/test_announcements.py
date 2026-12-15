import queue
import threading
import time
import unittest

from announcements import (
    AnnouncementPolicy,
    AnnouncementQueue,
    SpeechAnnouncement,
    select_priority_object,
)
from speech_output import SpeechWorkerStatus, speech_worker


def announcement(name, priority, created_at=None):
    if created_at is None:
        created_at = time.monotonic()
    return SpeechAnnouncement(name, f"I can see a {name}", priority, created_at)


class SelectionTests(unittest.TestCase):
    def test_priority_order_wins_and_fallback_is_stable(self):
        priorities = ["person", "car", "dog"]
        self.assertEqual(select_priority_object({"dog", "car"}, priorities), "car")
        self.assertEqual(select_priority_object({"zebra", "chair"}, priorities), "chair")
        self.assertIsNone(select_priority_object(set(), priorities))

    def test_class_requires_consecutive_frames_and_tolerates_confirmed_dropouts(self):
        policy = AnnouncementPolicy(["person"], max_missing_frames=2)
        self.assertIsNone(policy.update({"person"}, now=0.0))
        self.assertIsNone(policy.update({"person"}, now=0.1))
        first = policy.update({"person"}, now=0.2)
        self.assertEqual(first.object_name, "person")

        # A confirmed class stays confirmed through two missed frames.
        self.assertEqual(policy._confirm_classes(set()), {"person"})
        self.assertEqual(policy._confirm_classes(set()), {"person"})
        self.assertEqual(policy._confirm_classes(set()), set())

    def test_cooldown_blocks_new_lower_preference_until_elapsed(self):
        policy = AnnouncementPolicy(["person"], cooldown_seconds=5, max_missing_frames=0)
        first = None
        for tick in (0.0, 0.1, 0.2):
            first = policy.update({"person"}, now=tick)
        policy.mark_queued(first)

        policy.update(set(), now=0.3)
        second = None
        for tick in (0.4, 0.5, 0.6):
            second = policy.update({"chair"}, now=tick)
        self.assertIsNone(second)

        second = policy.update({"chair"}, now=5.2)
        self.assertEqual(second.object_name, "chair")

    def test_new_higher_preference_scene_change_can_bypass_cooldown(self):
        policy = AnnouncementPolicy(["person", "dog"], cooldown_seconds=5)
        first = None
        for tick in (0.0, 0.1, 0.2):
            first = policy.update({"dog"}, now=tick)
        policy.mark_queued(first)

        policy.update({"dog", "person"}, now=0.3)
        changed = policy.update({"dog", "person"}, now=0.4)
        changed = policy.update({"dog", "person"}, now=0.5)
        self.assertEqual(changed.object_name, "person")

    def test_queued_class_is_not_repeated_until_absent_past_grace_period(self):
        policy = AnnouncementPolicy(
            ["dog"], cooldown_seconds=0, grace_period_seconds=2, max_missing_frames=0
        )
        first = None
        for tick in (0.0, 0.1, 0.2):
            first = policy.update({"dog"}, now=tick)
        policy.mark_queued(first)
        self.assertIsNone(policy.update({"dog"}, now=0.3))

        policy.update(set(), now=0.4)
        policy.update(set(), now=2.3)
        repeat = None
        for tick in (2.4, 2.5, 2.6):
            repeat = policy.update({"dog"}, now=tick)
        self.assertEqual(repeat.object_name, "dog")

    def test_bottle_is_selected_and_announced(self):
        priorities = ["person", "dog", "bottle"]
        policy = AnnouncementPolicy(priorities)

        first = None
        for tick in (0.0, 0.1, 0.2):
            first = policy.update({"bottle"}, now=tick)

        self.assertEqual(first.object_name, "bottle")
        policy.mark_queued(first)

        self.assertIsNone(policy.update({"bottle"}, now=0.4))
        self.assertIsNone(policy.update({"bottle"}, now=5.3))
        current_time = [0.0]
        policy = AnnouncementPolicy(["dog"], clock=lambda: current_time[0])
        speech_queue = AnnouncementQueue(max_age_seconds=5, clock=lambda: current_time[0])
        item = None
        for tick in (0.0, 0.1, 0.2):
            current_time[0] = tick
            item = policy.update({"dog"})
        self.assertTrue(speech_queue.put(item))
        policy.mark_queued(item)

        current_time[0] = 6.0
        with self.assertRaises(queue.Empty):
            speech_queue.get_nowait()
        for dropped in speech_queue.drain_dropped():
            policy.mark_unqueued(dropped.object_name)

        retry = policy.update({"dog"})
        self.assertEqual(retry.object_name, "dog")

    def test_class_replaced_in_queue_can_be_announced_if_still_selected_later(self):
        current_time = [0.0]
        policy = AnnouncementPolicy(
            ["person", "dog"], cooldown_seconds=0, max_missing_frames=0,
            clock=lambda: current_time[0],
        )
        speech_queue = AnnouncementQueue(clock=lambda: current_time[0])
        dog = None
        for tick in (0.0, 0.1, 0.2):
            current_time[0] = tick
            dog = policy.update({"dog"})
        self.assertTrue(speech_queue.put(dog))
        policy.mark_queued(dog)

        person = None
        for tick in (0.3, 0.4, 0.5):
            current_time[0] = tick
            person = policy.update({"dog", "person"})
        result = speech_queue.put(person)
        self.assertTrue(result)
        self.assertIs(result.replaced, dog)
        policy.mark_unqueued(result.replaced.object_name)
        policy.mark_queued(person)

        current_time[0] = 0.6
        dog_again = policy.update({"dog"})
        self.assertEqual(dog_again.object_name, "dog")


class AnnouncementQueueTests(unittest.TestCase):
    def test_queue_has_one_pending_item_and_replaces_with_better_priority(self):
        speech_queue = AnnouncementQueue()
        self.assertTrue(speech_queue.put(announcement("chair", 6)))
        self.assertEqual(speech_queue.pending_count, 1)
        self.assertFalse(speech_queue.put(announcement("bottle", 7)))
        self.assertTrue(speech_queue.put(announcement("person", 0)))
        self.assertEqual(speech_queue.pending_count, 1)
        self.assertEqual(speech_queue.get_nowait().object_name, "person")

    def test_replacement_reports_the_pending_class_that_was_dropped(self):
        speech_queue = AnnouncementQueue()
        dropped = announcement("dog", 5)
        self.assertTrue(speech_queue.put(dropped))
        result = speech_queue.put(announcement("person", 0))
        self.assertTrue(result)
        self.assertIs(result.replaced, dropped)

    def test_same_pending_object_is_refreshed(self):
        current_time = [10.0]
        speech_queue = AnnouncementQueue(clock=lambda: current_time[0])
        older = announcement("person", 0, created_at=9.0)
        newer = announcement("person", 0, created_at=10.0)
        self.assertTrue(speech_queue.put(older))
        self.assertTrue(speech_queue.put(newer))
        self.assertIs(speech_queue.get_nowait(), newer)

    def test_expired_pending_announcement_is_not_returned(self):
        current_time = [10.0]
        speech_queue = AnnouncementQueue(max_age_seconds=5, clock=lambda: current_time[0])
        self.assertTrue(speech_queue.put(announcement("person", 0, created_at=10.0)))
        current_time[0] = 20.0
        self.assertEqual(speech_queue.pending_count, 0)
        with self.assertRaises(queue.Empty):
            speech_queue.get_nowait()
        self.assertEqual([item.object_name for item in speech_queue.drain_dropped()], ["person"])

    def test_active_class_is_not_queued_again_while_being_spoken(self):
        speech_queue = AnnouncementQueue()
        item = announcement("person", 0)
        self.assertTrue(speech_queue.put(item))
        self.assertIs(speech_queue.get_nowait(), item)
        self.assertFalse(speech_queue.put(announcement("person", 0)))
        speech_queue.complete(item)
        self.assertTrue(speech_queue.put(announcement("person", 0)))

    def test_close_discards_pending_item_and_unblocks_waiter(self):
        speech_queue = AnnouncementQueue()
        result = []
        waiter = threading.Thread(target=lambda: result.append(speech_queue.get()))
        waiter.start()
        speech_queue.close()
        waiter.join(timeout=1.0)
        self.assertFalse(waiter.is_alive())
        self.assertEqual(result, [None])
        self.assertFalse(speech_queue.put(announcement("person", 0)))


class SpeechWorkerTests(unittest.TestCase):
    def test_worker_speaks_then_stops_cleanly(self):
        spoken = threading.Event()
        initialized = threading.Event()

        class FakeEngine:
            def setProperty(self, name, value):
                self.rate = value

            def say(self, text):
                self.text = text

            def runAndWait(self):
                spoken.set()

            def stop(self):
                pass

        def create_engine():
            initialized.set()
            return FakeEngine()

        speech_queue = AnnouncementQueue()
        status = SpeechWorkerStatus()
        worker = threading.Thread(target=speech_worker, args=(speech_queue, status, create_engine))
        worker.start()
        self.assertTrue(initialized.wait(timeout=1.0))
        self.assertTrue(speech_queue.put(announcement("person", 0)))
        self.assertTrue(spoken.wait(timeout=1.0))
        speech_queue.close()
        worker.join(timeout=1.0)
        self.assertFalse(worker.is_alive())
        self.assertIsNone(status.failure)

    def test_worker_initialization_failure_is_reported(self):
        speech_queue = AnnouncementQueue()
        status = SpeechWorkerStatus()

        def fail_to_initialize():
            raise OSError("speech backend unavailable")

        speech_worker(speech_queue, status, fail_to_initialize)
        self.assertIsInstance(status.failure, OSError)
        with self.assertRaisesRegex(RuntimeError, "Speech worker failed"):
            status.raise_if_unhealthy(10, 10)

    def test_worker_speech_exception_is_reported_and_releases_active_item(self):
        class BrokenEngine:
            def setProperty(self, _name, _value):
                pass

            def say(self, _text):
                pass

            def runAndWait(self):
                raise RuntimeError("playback failed")

            def stop(self):
                pass

        speech_queue = AnnouncementQueue()
        status = SpeechWorkerStatus()
        item = announcement("person", 0)
        self.assertTrue(speech_queue.put(item))
        worker = threading.Thread(
            target=speech_worker,
            args=(speech_queue, status, BrokenEngine),
        )
        worker.start()
        worker.join(timeout=1.0)
        self.assertFalse(worker.is_alive())
        self.assertIsInstance(status.failure, RuntimeError)
        self.assertTrue(speech_queue.put(announcement("person", 0)))

    def test_worker_stall_and_startup_timeouts_are_detected(self):
        current_time = [0.0]
        status = SpeechWorkerStatus(clock=lambda: current_time[0])
        current_time[0] = 11.0
        with self.assertRaisesRegex(RuntimeError, "initialization timed out"):
            status.raise_if_unhealthy(10, 20)

        status.mark_ready()
        status.mark_speaking()
        current_time[0] = 32.0
        with self.assertRaisesRegex(RuntimeError, "appears stalled"):
            status.raise_if_unhealthy(10, 20)


if __name__ == "__main__":
    unittest.main()
