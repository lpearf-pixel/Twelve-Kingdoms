import json
import tempfile
import unittest
from pathlib import Path

from worker.queue import Queue
from worker.service import run_one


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


if __name__ == "__main__":
    unittest.main()
