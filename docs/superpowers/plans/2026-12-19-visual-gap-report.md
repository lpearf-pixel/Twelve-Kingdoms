# Visual Gap Report Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Generate a read-only, reproducible report of roster characters with no timecoded TV frame.

**Architecture:** A pure report function reads the roster and frame CSVs. The worker runs it as a durable task on the daily discovery cycle; a `gaps` CLI command requests the same task immediately. Reports stay under the private worker home.

**Tech Stack:** Python standard library, CSV, JSON, existing SQLite task queue and unittest suite.

**Spec:** Approved conversation design: local-only gap list from existing roster/frame data; no image downloads, public-data edits, invented priorities, or model calls.

## Global Constraints

- Use only existing local CSV data; make no network requests and no public catalog edits.
- Determine coverage only from non-empty `Tubi正片时间` rows in `data/tv-frames.csv`.
- Preserve existing roster `人物`, `分组`, `状态`, and `已截图数量` values in report entries; assign no priority.
- Keep runtime state and reports under the private worker home.
- Add no dependencies and preserve current CLI/service behavior.

## Review Focus

- Empty/malformed CSV: report a clear issue rather than claiming zero gaps; cover with a failing-input test.
- Duplicate frame rows or repeated character names: count unique roster characters and unique covered names; cover with a fixture test.
- Roster names absent from the frame table: include exactly once in `missing`; cover with fixture assertions.
- Frame rows with blank timecode: do not mark a character covered; cover with a fixture test.
- Existing status text may say a third-party image exists: retain the text but do not treat it as a timecoded TV frame; cover with fixture assertions.

---

### Task 1: Deterministic visual coverage report

**Files:**
- Create: `worker/gaps.py`
- Create: `worker/tests/test_gaps.py`

**Interfaces:**
- Produces `visual_gap_report(project_root: str | Path) -> dict` with `roster_count`, `covered_count`, `missing_count`, and `missing` entries containing `character`, `group`, `status`, and `catalog_screenshot_count`.
- A roster name is covered only if it occurs in a frame row with non-empty `Tubi正片时间`.

- [x] Write tests for a fixture with covered, missing, duplicate, and blank-timecode rows, plus a missing/invalid input case.
- [x] Run `python3 -m unittest worker.tests.test_gaps -v`; confirmed the expected missing-module import error.
- [x] Implement the smallest pure CSV reader/report function.
- [x] Re-run the focused test; both tests pass.

### Task 2: Durable worker and CLI integration

**Files:**
- Modify: `worker/service.py`
- Modify: `worker/cli.py`
- Modify: `worker/tests/test_service.py`
- Modify: `worker/tests/test_cli.py`
- Modify: `worker/README.md`

**Interfaces:**
- `run_one` handles task type `visual_gap_report` and writes `visual-gaps-<task_id>.json` in the private reports folder.
- Daily discovery enqueues one idempotent `visual-gap-report:<date>` task.
- `tk-worker gaps` enqueues and executes one immediate report task and prints its result.

- [x] Test that the report task succeeds and persists its JSON under the private home.
- [x] Test `gaps` CLI output and the scheduled idempotency key.
- [x] Run focused tests and the complete worker test suite (17 tests pass; first sandbox attempt denied a loopback socket, rerun with socket permission passed).
- [ ] Run `python3 tools/build_cast.py`, verify `git diff --check`, and run one real installed `gaps` task against the current 71-person data. Build and diff checks pass. Installed smoke test is blocked: installer refuses to overwrite a differing existing private `cli.py`, and user systemd bus is inaccessible in this session; no runtime files were overwritten.
- [ ] Commit only this plan and feature files; push normally only if origin has not advanced.
