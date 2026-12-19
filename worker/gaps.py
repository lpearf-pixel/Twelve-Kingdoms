"""Read-only reports for characters lacking timecoded TV frames."""

from __future__ import annotations

import csv
from pathlib import Path


def _read_rows(path: Path, required: set[str]) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = required - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"{path.name} missing required columns: {', '.join(sorted(missing))}")
        return list(reader)


def visual_gap_report(project_root: str | Path) -> dict:
    """List unique roster entries with no non-empty timecoded TV-frame row."""
    root = Path(project_root).resolve()
    roster_rows = _read_rows(
        root / "data/characters.csv", {"人物", "分组", "状态", "已截图数量"})
    frame_rows = _read_rows(root / "data/tv-frames.csv", {"角色", "Tubi正片时间"})

    roster: dict[str, dict[str, str]] = {}
    for row in roster_rows:
        name = row["人物"].strip()
        if name:
            roster.setdefault(name, {
                "character": name,
                "group": row["分组"],
                "status": row["状态"],
                "catalog_screenshot_count": row["已截图数量"],
            })

    covered = {row["角色"].strip() for row in frame_rows
               if row["角色"].strip() and row["Tubi正片时间"].strip()}
    missing = [entry for name, entry in roster.items() if name not in covered]
    return {
        "roster_count": len(roster),
        "covered_count": len(roster) - len(missing),
        "missing_count": len(missing),
        "missing": missing,
    }
