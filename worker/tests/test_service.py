import json
import tempfile
import unittest
from pathlib import Path

from worker.queue import Queue
from worker.service import enqueue_daily_tasks, run_one


PROJECT = Path(__file__).resolve().parents[2]


class ServiceTests(unittest.TestCase):
    def test_run_one_persists_a_deterministic_audit_report(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            queue = Queue(home / "state/queue.sqlite3")
            task_id = queue.enqueue("project_audit", "audit:test")

            result = run_one(queue, PROJECT, home)

            self.assertEqual(result["task_id"], task_id)
            self.assertEqual(queue.get(task_id)["status"], "SUCCESS")
            report = json.loads(Path(queue.get(task_id)["result_path"]).read_text())
            self.assertEqual(report["approved_designs"], 11)
            self.assertEqual(report["issues"], [])

    def test_visual_gap_task_persists_private_report(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            queue = Queue(home / "state/queue.sqlite3")
            task_id = queue.enqueue("visual_gap_report", "gaps:test")

            result = run_one(queue, PROJECT, home)

            task = queue.get(task_id)
            self.assertEqual(result["status"], "SUCCESS")
            self.assertEqual(task["status"], "SUCCESS")
            self.assertTrue(task["result_path"].endswith(f"visual-gaps-{task_id}.json"))
            report = json.loads(Path(task["result_path"]).read_text())
            self.assertEqual(report["roster_count"], 69)
            self.assertEqual(report["missing_count"], 37)

    def test_daily_discovery_is_idempotent_for_gap_reports(self):
        with tempfile.TemporaryDirectory() as temp:
            queue = Queue(Path(temp) / "state/queue.sqlite3")

            first = enqueue_daily_tasks(queue, "2026-12-19")
            second = enqueue_daily_tasks(queue, "2026-12-19")

            self.assertEqual(first, second)
            tasks = queue.list_tasks()
            self.assertEqual({task["task_type"] for task in tasks},
                             {"project_audit", "visual_gap_report"})
            gap_task = next(task for task in tasks if task["task_type"] == "visual_gap_report")
            self.assertEqual(gap_task["idempotency_key"], "visual-gap-report:2026-12-19")


if __name__ == "__main__":
    unittest.main()
