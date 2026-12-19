import sqlite3
import tempfile
import unittest
from pathlib import Path

from worker.queue import Queue


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.queue = Queue(Path(self.temp.name) / "state.sqlite3")

    def tearDown(self):
        self.temp.cleanup()

    def test_enqueue_is_idempotent_and_claims_one_due_task(self):
        first = self.queue.enqueue("project_audit", "audit:today", priority=1)
        duplicate = self.queue.enqueue("project_audit", "audit:today", priority=1)

        self.assertEqual(first, duplicate)
        task = self.queue.claim_next()
        self.assertEqual(task["task_id"], first)
        self.assertEqual(task["status"], "RUNNING")
        self.assertIsNone(self.queue.claim_next())

    def test_interrupted_running_tasks_resume_as_retry(self):
        task_id = self.queue.enqueue("project_audit", "audit:today")
        self.queue.claim_next()

        recovered = self.queue.recover_running()

        self.assertEqual(recovered, 1)
        task = self.queue.get(task_id)
        self.assertEqual(task["status"], "RETRY")
        self.assertIn("interrupted", task["last_error"])

    def test_review_decisions_are_persistent_and_terminal(self):
        review_id = self.queue.add_review(
            character_id="C001",
            image_id="AC14552",
            source_url="https://example.invalid/reference",
            image_url="https://example.invalid/image.jpg",
            variant_id="school",
            concern="verify identity",
            evidence="existing approved hash",
            recommendation="compare against the recorded hash",
        )

        self.assertTrue(self.queue.decide_review(review_id, "APPROVE"))
        self.assertFalse(self.queue.decide_review(review_id, "REJECT"))
        review = self.queue.get_review(review_id)
        self.assertEqual(review["status"], "APPROVE")

    def test_operator_can_requeue_a_blocked_task_without_duplicating_it(self):
        task_id = self.queue.enqueue("project_audit", "audit:blocked")
        self.queue.claim_next()
        self.queue.finish(task_id, "BLOCKED", error="disk check failed")

        self.assertTrue(self.queue.retry(task_id))
        self.assertEqual(self.queue.get(task_id)["status"], "PENDING")
        self.assertFalse(self.queue.retry(task_id))
        self.assertEqual(len(self.queue.list_tasks()), 1)


if __name__ == "__main__":
    unittest.main()
