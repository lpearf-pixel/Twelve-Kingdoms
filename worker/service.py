"""Single-instance scheduler and low-cost local task executor."""

from __future__ import annotations

import fcntl
import json
import logging
import os
import signal
import threading
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

from worker.audit import audit_project
from worker.gaps import visual_gap_report
from worker.queue import Queue, now

DEFAULTS = {
    "scheduler_interval": 60,
    "discovery_interval": 900,
    "cloud_worker_concurrency": 1,
    "local_worker_concurrency": 1,
    "task_timeout": 1200,
    "max_retry": 2,
    "daily_cloud_call_limit": 24,
    "cloud_enabled": False,
    "local_model_enabled": False,
    "minimum_free_disk_mb": 500,
}


def load_settings(home: Path) -> dict:
    path = home / "config/settings.json"
    settings = dict(DEFAULTS)
    if path.is_file():
        settings.update(json.loads(path.read_text(encoding="utf-8")))
    return settings


def setup_logging(home: Path) -> None:
    path = home / "logs/worker.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    if not root.handlers:
        handler = RotatingFileHandler(path, maxBytes=2_000_000, backupCount=3,
                                     encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        root.addHandler(handler)
        root.setLevel(logging.INFO)


def enqueue_daily_tasks(queue: Queue, day: str) -> tuple[str, str]:
    audit_id = queue.enqueue("project_audit", f"project-audit:{day}", priority=10)
    gaps_id = queue.enqueue("visual_gap_report", f"visual-gap-report:{day}", priority=8)
    return audit_id, gaps_id


def run_one(queue: Queue, project: Path, home: Path) -> dict | None:
    task = queue.claim_next()
    if task is None:
        return None
    task_type = task["task_type"]
    if task_type not in {"project_audit", "visual_gap_report"}:
        queue.finish(task["task_id"], "BLOCKED", error="unsupported task type")
        return {"task_id": task["task_id"], "status": "BLOCKED"}
    try:
        report = (audit_project(project) if task_type == "project_audit"
                  else visual_gap_report(project))
        report.update(task_id=task["task_id"], checked_at=now(), project=str(project))
        folder = home / "reports"
        folder.mkdir(parents=True, exist_ok=True)
        prefix = "audit" if task_type == "project_audit" else "visual-gaps"
        report_path = folder / f"{prefix}-{task['task_id']}.json"
        temp_path = report_path.with_suffix(".tmp")
        temp_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
        os.replace(temp_path, report_path)
        status = "SUCCESS" if not report.get("issues") else "BLOCKED"
        queue.finish(task["task_id"], status,
                     error="; ".join(report.get("issues", [])) or None,
                     checkpoint={"phase": "complete"}, result_path=str(report_path))
        logging.info("task=%s type=%s status=%s", task["task_id"], task_type, status)
        return {"task_id": task["task_id"], "status": status,
                "result_path": str(report_path), "report": report}
    except Exception as exc:
        queue.finish(task["task_id"], "BLOCKED",
                     error=f"local audit failed: {type(exc).__name__}",
                     checkpoint={"phase": "audit", "resume": "retry after local inspection"})
        logging.exception("task=%s failed", task["task_id"])
        return {"task_id": task["task_id"], "status": "BLOCKED",
                "error": type(exc).__name__}


def acquire_lock(home: Path):
    path = home / "state/worker.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open("a+")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    handle.write(f"{os.getpid()}\n")
    handle.flush()
    return handle


def run_loop(home: Path, project: Path) -> int:
    lock = acquire_lock(home)
    if lock is None:
        logging.error("another worker already holds the instance lock")
        return 2
    setup_logging(home)
    settings = load_settings(home)
    queue = Queue(home / "state/queue.sqlite3")
    recovered = queue.recover_running()
    if recovered:
        logging.warning("recovered %d interrupted tasks", recovered)
    stop = threading.Event()

    def request_stop(_signum, _frame):
        stop.set()

    old_term = signal.signal(signal.SIGTERM, request_stop)
    old_int = signal.signal(signal.SIGINT, request_stop)
    last_discovery = 0.0
    try:
        while not stop.is_set():
            current = time.monotonic()
            if current - last_discovery >= max(60, int(settings["discovery_interval"])):
                day = now()[:10]
                enqueue_daily_tasks(queue, day)
                last_discovery = current
            if run_one(queue, project, home) is None:
                stop.wait(max(1, int(settings["scheduler_interval"])))
    finally:
        signal.signal(signal.SIGTERM, old_term)
        signal.signal(signal.SIGINT, old_int)
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()
    return 0
