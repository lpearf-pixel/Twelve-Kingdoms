import csv
import tempfile
import unittest
from pathlib import Path

from worker.gaps import visual_gap_report


class VisualGapReportTests(unittest.TestCase):
    def test_reports_unique_roster_characters_without_timecoded_frames(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "data").mkdir()
            roster = [
                {"人物": "甲", "分组": "庆国", "状态": "已截图", "已截图数量": "1"},
                {"人物": "乙", "分组": "雁国", "状态": "待截图（已有候选造型）", "已截图数量": "0"},
                {"人物": "丙", "分组": "戴国", "状态": "待核正片", "已截图数量": "0"},
                {"人物": "乙", "分组": "雁国", "状态": "待截图（已有候选造型）", "已截图数量": "0"},
            ]
            frames = [
                {"角色": "甲", "Tubi正片时间": "00:10"},
                {"角色": "甲", "Tubi正片时间": "00:10"},
                {"角色": "乙", "Tubi正片时间": ""},
                {"角色": "非档案角色", "Tubi正片时间": "00:20"},
            ]
            self._write_csv(root / "data/characters.csv", roster)
            self._write_csv(root / "data/tv-frames.csv", frames)

            report = visual_gap_report(root)

            self.assertEqual(report["roster_count"], 3)
            self.assertEqual(report["covered_count"], 1)
            self.assertEqual(report["missing_count"], 2)
            self.assertEqual(report["missing"], [
                {"character": "乙", "group": "雁国",
                 "status": "待截图（已有候选造型）", "catalog_screenshot_count": "0"},
                {"character": "丙", "group": "戴国",
                 "status": "待核正片", "catalog_screenshot_count": "0"},
            ])

    def test_missing_required_column_fails_with_file_and_column_name(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "data").mkdir()
            self._write_csv(root / "data/characters.csv", [
                {"人物": "甲", "分组": "庆国", "状态": "待截图", "已截图数量": "0"},
            ])
            self._write_csv(root / "data/tv-frames.csv", [
                {"角色": "甲", "时间": "00:10"},
            ])

            with self.assertRaisesRegex(ValueError, r"tv-frames\.csv.*Tubi正片时间"):
                visual_gap_report(root)

    @staticmethod
    def _write_csv(path, rows):
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    unittest.main()
