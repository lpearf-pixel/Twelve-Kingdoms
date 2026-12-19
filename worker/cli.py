"""Command-line controls for the Twelve Kingdoms local worker."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from worker.queue import Queue
from worker.review import make_review_server
from worker.service import load_settings, run_loop, run_one, setup_logging


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="tk-worker")
    root.add_argument("--home", type=Path, default=Path(
        os.environ.get("TK_WORKER_HOME", "~/services/twelve-kingdoms-worker")).expanduser())
    root.add_argument("--project", type=Path, default=Path(
        os.environ.get("TK_PROJECT_ROOT", Path(__file__).resolve().parents[1])))
    commands = root.add_subparsers(dest="command", required=True)
    for name in ("status", "start", "stop", "restart", "logs", "queue", "report",
                 "doctor", "run-once", "run-loop", "install", "uninstall", "gaps"):
        command = commands.add_parser(name)
        if name == "logs":
            command.add_argument("--tail", type=int, default=80)
        if name == "retry":
            command.add_argument("task_id")
    retry = commands.add_parser("retry")
    retry.add_argument("task_id")
    review = commands.add_parser("review")
    review.add_argument("action", nargs="?", choices=("serve", "add"), default="serve")
    review.add_argument("--port", type=int, default=8765)
    for flag in ("character-id", "image-id", "source-url", "image-url", "concern",
                 "evidence", "recommendation"):
        review.add_argument("--" + flag, dest=flag.replace("-", "_"))
    review.add_argument("--variant-id")
    return root


def _queue(home: Path) -> Queue:
    return Queue(home / "state/queue.sqlite3")


def _proc_matches(pid: int) -> bool:
    try:
        command = Path(f"/proc/{pid}/cmdline").read_bytes()
        return b"worker.cli" in command and b"run-loop" in command
    except (OSError, ProcessLookupError):
        return False


def _running(home: Path) -> int | None:
    pid_file = home / "state/worker.pid"
    try:
        pid = int(pid_file.read_text().strip())
    except (OSError, ValueError):
        return None
    return pid if _proc_matches(pid) else None


def _systemd_user_available() -> bool:
    try:
        result = subprocess.run(["systemctl", "--user", "is-system-running"],
                                capture_output=True, text=True, timeout=3)
        return result.stdout.strip().lower() in {
            "running", "degraded", "maintenance", "starting", "stopping",
        }
    except (OSError, subprocess.TimeoutExpired):
        return False


def _systemd_unit() -> Path:
    return Path.home() / ".config/systemd/user/tk-worker.service"


def _systemd_pid() -> int | None:
    if not _systemd_unit().is_file() or not _systemd_user_available():
        return None
    try:
        result = subprocess.run(["systemctl", "--user", "show", "tk-worker.service",
                                 "--property=MainPID", "--value"],
                                capture_output=True, text=True, timeout=3)
        pid = int(result.stdout.strip())
        return pid if result.returncode == 0 and pid > 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def _start(args) -> int:
    args.home.mkdir(parents=True, exist_ok=True)
    args.project = args.project.resolve()
    unit = Path.home() / ".config/systemd/user/tk-worker.service"
    if unit.is_file() and _systemd_user_available():
        result = subprocess.run(["systemctl", "--user", "start", "tk-worker.service"])
        return result.returncode
    if _running(args.home):
        print("worker already running")
        return 0
    _queue(args.home)
    (args.home / "logs").mkdir(parents=True, exist_ok=True)
    pid_file = args.home / "state/worker.pid"
    pid_file.unlink(missing_ok=True)
    code_root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, PYTHONPATH=str(code_root) + os.pathsep + os.environ.get("PYTHONPATH", ""))
    command = [sys.executable, "-m", "worker.cli", "--home", str(args.home),
               "--project", str(args.project), "run-loop"]
    first_child = os.fork()
    if first_child == 0:
        try:
            os.setsid()
            daemon_pid = os.fork()
            if daemon_pid:
                os._exit(0)
            os.chdir(code_root)
            null_fd = os.open(os.devnull, os.O_RDONLY)
            os.dup2(null_fd, 0)
            log_fd = os.open(args.home / "logs/worker.log",
                             os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            os.dup2(log_fd, 1)
            os.dup2(log_fd, 2)
            os.close(log_fd)
            temp_pid = pid_file.with_suffix(".pid.tmp")
            temp_pid.write_text(f"{os.getpid()}\n")
            os.replace(temp_pid, pid_file)
            os.execve(sys.executable, command, env)
        except BaseException as exc:
            try:
                os.write(2, f"worker bootstrap failed: {type(exc).__name__}\n".encode())
            finally:
                os._exit(1)
    _, status = os.waitpid(first_child, 0)
    if not os.WIFEXITED(status) or os.WEXITSTATUS(status):
        print("worker failed to detach; inspect tk-worker logs")
        return 1
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        pid = _running(args.home)
        if pid:
            print(f"worker started (pid {pid}); systemd user manager unavailable, using fallback")
            return 0
        time.sleep(0.1)
    pid_file.unlink(missing_ok=True)
    print("worker exited during startup; inspect tk-worker logs")
    return 1


def _stop(home: Path) -> int:
    if _systemd_unit().is_file() and _systemd_user_available():
        result = subprocess.run(["systemctl", "--user", "stop", "tk-worker.service"])
        return result.returncode
    pid = _running(home)
    if pid is None:
        print("worker is not running")
        (home / "state/worker.pid").unlink(missing_ok=True)
        return 0
    os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if not _proc_matches(pid):
            (home / "state/worker.pid").unlink(missing_ok=True)
            print("worker stopped")
            return 0
        time.sleep(0.2)
    print(f"worker {pid} did not stop within 30 seconds")
    return 1


def _install(args) -> int:
    home = args.home.resolve()
    project = args.project.resolve()
    source = Path(__file__).resolve().parent
    local_bin = home / "bin"
    app = home / "app/worker"
    source_files = list(source.glob("*.py"))
    wrapper_source = project / "bin/tk-worker"
    settings_file = home / "config/settings.json"
    config_dir = Path.home() / ".config/systemd/user"
    unit_path = config_dir / "tk-worker.service"
    unit_text = f"""[Unit]
Description=Twelve Kingdoms research worker
After=default.target

[Service]
Type=simple
Environment=TK_WORKER_HOME={home}
Environment=TK_PROJECT_ROOT={project}
Environment=PYTHONPATH={home}/app
ExecStart=/usr/bin/python3 -m worker.cli --home {home} --project {project} run-loop
Restart=on-failure
RestartSec=20
TimeoutStopSec=30
KillSignal=SIGTERM

[Install]
WantedBy=default.target
"""
    targets = [(path, app / path.name) for path in source_files]
    targets.append((wrapper_source, local_bin / "tk-worker"))
    for source_path, target_path in targets:
        if target_path.exists() and source_path.read_bytes() != target_path.read_bytes():
            print(f"refusing to overwrite local file: {target_path}")
            return 1
    if unit_path.exists() and unit_path.read_text(encoding="utf-8") != unit_text:
        print(f"refusing to overwrite service unit: {unit_path}")
        return 1
    app.mkdir(parents=True, exist_ok=True)
    local_bin.mkdir(parents=True, exist_ok=True)
    for source_path, target_path in targets:
        if not target_path.exists():
            shutil.copy2(source_path, target_path)
    (home / "state").mkdir(exist_ok=True)
    (home / "logs").mkdir(exist_ok=True)
    (home / "reports").mkdir(exist_ok=True)
    settings_file.parent.mkdir(parents=True, exist_ok=True)
    if not settings_file.exists():
        from worker.service import DEFAULTS
        settings_file.write_text(json.dumps(DEFAULTS, indent=2) + "\n")
    config_dir.mkdir(parents=True, exist_ok=True)
    if not unit_path.exists():
        unit_path.write_text(unit_text)
    if not _systemd_user_available():
        print(f"runtime installed at {home}; systemd user manager unavailable, unit staged at {unit_path}")
        return 2
    for command in (("daemon-reload",), ("enable", "--now", "tk-worker.service")):
        result = subprocess.run(["systemctl", "--user", *command])
        if result.returncode:
            return result.returncode
    print(f"runtime installed and enabled at {home}")
    return 0


def _uninstall(home: Path) -> int:
    if _systemd_user_available():
        subprocess.run(["systemctl", "--user", "disable", "--now", "tk-worker.service"],
                       check=False)
    else:
        _stop(home)
    unit = Path.home() / ".config/systemd/user/tk-worker.service"
    unit.unlink(missing_ok=True)
    if _systemd_user_available():
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
    print(f"service definition removed; state, logs, reports and installed code kept at {home}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    args.home = args.home.expanduser().resolve()
    args.project = args.project.expanduser().resolve()
    if args.command == "install":
        return _install(args)
    if args.command == "uninstall":
        return _uninstall(args.home)
    if args.command == "start":
        return _start(args)
    if args.command == "stop":
        return _stop(args.home)
    if args.command == "restart":
        if _stop(args.home):
            return 1
        return _start(args)
    if args.command == "run-loop":
        setup_logging(args.home)
        return run_loop(args.home, args.project)
    if args.command == "run-once":
        queue = _queue(args.home)
        key = "project-audit:manual:" + datetime.now(timezone.utc).strftime("%Y%m%d%H%M")
        queue.enqueue("project_audit", key, priority=100)
        result = run_one(queue, args.project, args.home)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result and result["status"] == "SUCCESS" else 1
    if args.command == "gaps":
        queue = _queue(args.home)
        task_id = queue.enqueue("visual_gap_report", "visual-gap-report:manual:" + uuid.uuid4().hex,
                                priority=100)
        result = run_one(queue, args.project, args.home)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result and result["task_id"] == task_id and result["status"] == "SUCCESS" else 1
    if args.command == "status":
        queue = _queue(args.home)
        pid = _running(args.home) or _systemd_pid()
        print(json.dumps({"running": pid is not None,
                          "pid": pid, "project": str(args.project),
                          "model": "L0 deterministic", "cloud_enabled": False,
                          "counts": queue.counts()}, ensure_ascii=False, indent=2))
        return 0
    if args.command == "queue":
        print(json.dumps(_queue(args.home).list_tasks(), ensure_ascii=False, indent=2))
        return 0
    if args.command == "report":
        reports = sorted((args.home / "reports").glob("audit-*.json"),
                         key=lambda path: path.stat().st_mtime, reverse=True)
        if not reports:
            print("no local audit report")
            return 1
        print(reports[0].read_text(encoding="utf-8"), end="")
        return 0
    if args.command == "retry":
        if not _queue(args.home).retry(args.task_id):
            print("task missing or not in a retryable state")
            return 1
        print("task requeued")
        return 0
    if args.command == "logs":
        path = args.home / "logs/worker.log"
        print("".join(path.read_text(encoding="utf-8").splitlines(True)[-max(1, args.tail):]),
              end="") if path.exists() else print("no worker log")
        return 0
    if args.command == "doctor":
        disk = shutil.disk_usage(args.project)
        print(json.dumps({"python": sys.version.split()[0], "sqlite": __import__("sqlite3").sqlite_version,
                          "project_exists": args.project.is_dir(), "free_disk_bytes": disk.free,
                          "codex_cli": shutil.which("codex"), "ollama": shutil.which("ollama"),
                          "systemd_user_manager": _systemd_user_available(),
                          "cloud_enabled": load_settings(args.home).get("cloud_enabled", False)},
                         ensure_ascii=False, indent=2))
        return 0
    if args.command == "review":
        queue = _queue(args.home)
        if args.action == "add":
            required = ("character_id", "image_id", "source_url", "image_url", "concern",
                        "evidence", "recommendation")
            missing = [key for key in required if not getattr(args, key)]
            if missing:
                print("missing: " + ", ".join(missing))
                return 2
            review_id = queue.add_review(**{key: getattr(args, key) for key in required},
                                         variant_id=args.variant_id)
            print(review_id)
            return 0
        server = make_review_server(queue, args.port)
        print(f"review page: http://127.0.0.1:{server.server_address[1]}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
