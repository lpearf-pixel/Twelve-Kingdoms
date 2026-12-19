"""Deterministic, offline checks for the public character catalog."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path


TABLES = (
    "characters", "character-assets", "character-colors", "portrait-index",
    "tv-frames", "episodes", "episode-images", "design-references", "tonan-evidence",
)


def audit_project(project_root: str | Path) -> dict:
    root = Path(project_root).resolve()
    issues: list[str] = []
    counts: dict[str, int] = {}
    for name in TABLES:
        path = root / "data" / f"{name}.csv"
        try:
            with path.open(newline="", encoding="utf-8") as handle:
                rows = list(csv.reader(handle))
            if not rows:
                issues.append(f"empty CSV: data/{name}.csv")
                counts[name] = 0
                continue
            width = len(rows[0])
            malformed = [n + 1 for n, row in enumerate(rows[1:], 1) if len(row) != width]
            if malformed:
                issues.append(f"CSV column mismatch: data/{name}.csv rows {malformed[:8]}")
            counts[name] = len(rows) - 1
        except (OSError, UnicodeError, csv.Error) as exc:
            issues.append(f"cannot read data/{name}.csv: {type(exc).__name__}")
            counts[name] = 0

    try:
        cast = json.loads((root / "data/cast.json").read_text(encoding="utf-8"))
        index = json.loads((root / "characters/index.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return {"characters": 0, "approved_designs": 0, "tables": counts,
                "issues": issues + [f"invalid catalog JSON: {type(exc).__name__}"]}

    ids = cast.get("ids", {})
    expected_ids = set(ids.values())
    if len(expected_ids) != len(ids):
        issues.append("character IDs are not unique in data/cast.json")
    if len(index) != len(set(index)):
        issues.append("duplicate character name/alias in characters/index.json")

    approved = cast.get("approved_designs", {})
    observed_approved: set[str] = set()
    profiles = 0
    frame_count = 0
    for character_id in sorted(expected_ids):
        profile_path = root / "characters" / character_id / "profile.json"
        try:
            profile = json.loads(profile_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            issues.append(f"invalid profile {character_id}: {type(exc).__name__}")
            continue
        profiles += 1
        if profile.get("id") != character_id:
            issues.append(f"profile ID mismatch: {character_id}")
        if profile.get("name") not in ids or ids.get(profile.get("name")) != character_id:
            issues.append(f"profile name mismatch: {character_id}")
        for frame in profile.get("frames", []):
            frame_count += 1
            rel_path = frame.get("path")
            if rel_path:
                asset = (root / rel_path).resolve()
                if not asset.is_relative_to(root) or not asset.is_file():
                    issues.append(f"missing or unsafe frame path: {character_id}/{rel_path}")
                elif frame.get("sha256") and hashlib.sha256(asset.read_bytes()).hexdigest() != frame["sha256"]:
                    issues.append(f"frame hash mismatch: {character_id}/{rel_path}")
        for design in profile.get("design_references", []):
            ref_id = design.get("id")
            record = approved.get(ref_id)
            adopted = bool(design.get("project_approved"))
            if adopted:
                observed_approved.add(ref_id)
            if record:
                expected = {"character": character_id, "variant": design.get("variant"),
                            "sha256": design.get("sha256")}
                if record != expected or not adopted:
                    issues.append(f"approved design record mismatch: {ref_id}")
            elif adopted:
                issues.append(f"unrecorded design marked approved: {ref_id}")

    if profiles != len(expected_ids):
        issues.append(f"profile count mismatch: expected {len(expected_ids)}, found {profiles}")
    if observed_approved != set(approved):
        issues.append("approved design set differs from generated character profiles")
    return {
        "characters": profiles,
        "frames": frame_count,
        "approved_designs": len(observed_approved),
        "tables": counts,
        "issues": sorted(set(issues)),
    }
