import unittest
from pathlib import Path

from worker.audit import audit_project


PROJECT = Path(__file__).resolve().parents[2]


class ProjectAuditTests(unittest.TestCase):
    def test_existing_catalog_passes_and_preserves_approved_designs(self):
        report = audit_project(PROJECT)

        self.assertEqual(report["issues"], [])
        self.assertGreaterEqual(report["characters"], 61)
        self.assertGreaterEqual(report["approved_designs"], 11)

    def test_audit_is_deterministic(self):
        self.assertEqual(audit_project(PROJECT), audit_project(PROJECT))


if __name__ == "__main__":
    unittest.main()
