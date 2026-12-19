import io
import json
import tempfile
import unittest
import warnings
import gc
import os
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from worker.cli import main


PROJECT = Path(__file__).resolve().parents[2]


class CliTests(unittest.TestCase):
    def test_run_once_and_status_use_private_state(self):
        with tempfile.TemporaryDirectory() as temp:
            args = ["--home", temp, "--project", str(PROJECT)]
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(main([*args, "run-once"]), 0)
            self.assertIn('"status": "SUCCESS"', output.getvalue())
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(main([*args, "status"]), 0)
            self.assertIn('"SUCCESS": 1', output.getvalue())

    def test_gaps_command_runs_and_prints_a_private_coverage_report(self):
        with tempfile.TemporaryDirectory() as temp:
            args = ["--home", temp, "--project", str(PROJECT), "gaps"]
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(main(args), 0)
            self.assertIn('"status": "SUCCESS"', output.getvalue())
            self.assertIn('"missing_count": 37', output.getvalue())
            self.assertTrue(list((Path(temp) / "reports").glob("visual-gaps-*.json")))

    def test_fallback_service_start_stop_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temp:
            args = ["--home", temp, "--project", str(PROJECT)]
            with warnings.catch_warnings(record=True) as seen:
                warnings.simplefilter("always", ResourceWarning)
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(main([*args, "start"]), 0)
                    self.assertEqual(main([*args, "start"]), 0)
                    self.assertEqual(main([*args, "stop"]), 0)
                    self.assertEqual(main([*args, "stop"]), 0)
                gc.collect()
                self.assertEqual(seen, [])

    def test_systemd_service_status_and_stop_use_systemctl(self):
        with tempfile.TemporaryDirectory() as temp:
            unit = Path(temp) / ".config/systemd/user/tk-worker.service"
            unit.parent.mkdir(parents=True)
            unit.write_text("[Service]\\n")
            args = ["--home", str(Path(temp) / "worker"), "--project", str(PROJECT)]
            with (patch.dict(os.environ, {"HOME": temp}),
                  patch("worker.cli._systemd_user_available", return_value=True),
                  patch("worker.cli.subprocess.run", return_value=SimpleNamespace(
                      returncode=0, stdout="2345\n", stderr="")) as run,
                  redirect_stdout(io.StringIO()) as output):
                self.assertEqual(main([*args, "status"]), 0)
                self.assertIn('"running": true', output.getvalue())
                self.assertEqual(main([*args, "stop"]), 0)
            self.assertIn(["systemctl", "--user", "stop", "tk-worker.service"],
                          [call.args[0] for call in run.call_args_list])

    def test_install_stages_private_runtime_without_overwriting_local_edits(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp) / "services/worker"
            args = ["--home", str(home), "--project", str(PROJECT), "install"]
            with patch.dict(os.environ, {"HOME": temp}), \
                    patch("worker.cli._systemd_user_available", return_value=False), \
                    redirect_stdout(io.StringIO()):
                self.assertEqual(main(args), 2)
                unit = Path(temp) / ".config/systemd/user/tk-worker.service"
                config = json.loads((home / "config/settings.json").read_text())
                self.assertTrue(unit.is_file())
                self.assertFalse(config["cloud_enabled"])
                local_file = home / "app/worker/queue.py"
                local_file.write_text("local change\n")
                self.assertEqual(main(args), 1)
                self.assertEqual(local_file.read_text(), "local change\n")


if __name__ == "__main__":
    unittest.main()
