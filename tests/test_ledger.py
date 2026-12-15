import csv
import os
import unittest
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ledger import DateRange, brief, clock, export, month_bounds, parse_stamp, select
from main import default_database


class LedgerTests(unittest.TestCase):
    def test_date_range_validation(self):
        self.assertEqual(DateRange.parse(" ", "2024-02-29"), DateRange(None, date(2024, 2, 29)))
        for start, end in (("bad", ""), ("2026-03-10", "2026-03-09"), ("", "2025-02-29")):
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                DateRange.parse(start, end)

    def test_month_bounds(self):
        self.assertEqual(month_bounds(date(2024, 2, 12)), (date(2024, 2, 1), date(2024, 2, 29)))
        self.assertEqual(month_bounds(date(2026, 12, 3)), (date(2026, 12, 1), date(2026, 12, 31)))

    def test_datetime_input(self):
        self.assertEqual(parse_stamp(" 2026-04-04 11:22 "), datetime(2026, 4, 4, 11, 22))
        self.assertEqual(parse_stamp("2026-04-04 11:22:23"), datetime(2026, 4, 4, 11, 22, 23))
        with self.assertRaises(ValueError):
            parse_stamp("2026-13-42 25:05")

    def test_durations(self):
        self.assertEqual(clock(360000), "100:00:00")
        self.assertEqual(brief(3665), "1h 01m")
        self.assertEqual(brief(19), "19s")

    def test_unicode_search_and_numeric_sort(self):
        rows = [
            {"description": "Grüße", "project_name": "A", "duration_seconds": 97},
            {"description": "Test", "project_name": "GRÜSSE", "duration_seconds": 128},
            {"description": "", "project_name": "B", "duration_seconds": 2},
        ]
        self.assertEqual(select(rows, " Grüße ", "duration_seconds", True), [rows[1], rows[0]])

    def test_csv_quotes_text_and_neutralizes_formulas(self):
        rows = [
            {"id": 4, "description": 'Project, "proof"\nмай', "project_name": "=A1",
             "start_time": "2026-02-10 10:00:00", "end_time": "2026-02-10 10:01:00",
             "duration_seconds": 60},
        ]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "user.csv"
            export(path, rows)
            with path.open(encoding="utf-8-sig", newline="") as stream:
                exported = list(csv.DictReader(stream))
        self.assertEqual(exported[0]["description"], rows[0]["description"])
        self.assertEqual(exported[0]["project"], "'=A1")
        self.assertEqual(rows[0]["project_name"], "=A1")


class StorageTests(unittest.TestCase):
    def test_source_keeps_legacy_data_location(self):
        expected = Path(__file__).resolve().parents[1] / "data" / "time_tracker.db"
        self.assertEqual(default_database(), expected)

    def test_bundled_storage_and_legacy_folder(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {"LOCALAPPDATA": tmp}), \
                patch("sys.frozen", True, create=True), patch("sys.executable", str(Path(tmp) / "app.exe")):
            self.assertEqual(default_database(), Path(tmp) / "Half Past" / "time_tracker.db")
            old = Path(tmp) / "_internal" / "data" / "time_tracker.db"
            old.parent.mkdir(parents=True)
            old.touch()
            # Windows runners may expose the same temp directory under its 8.3 alias.
            self.assertTrue(default_database().samefile(old))
