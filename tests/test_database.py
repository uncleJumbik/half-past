"""Exercise the actual on-disk database, including multi-window failures."""
import sqlite3
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from database import TimeTrackerDB
from ledger import Totals


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "data" / "time_tracker.db"
        self.db = self.connect()
        self.project = self.db.list_projects()[0]["id"]
        self.start = datetime(2026, 12, 31, 23, 30)
        self.end = datetime(2027, 1, 1, 0, 15)

    def connect(self):
        db = TimeTrackerDB(self.path)
        self.addCleanup(db.close)
        return db

    def test_existing_database_reopens_with_original_rows_and_timer(self):
        self.db.create_entry(self.project, "Design", self.start, self.end)
        self.db.set_active_session(self.project, "Typesetting", self.end)
        self.db.close()
        db = self.connect()
        self.assertEqual(len(db.list_projects()), 1)
        self.assertEqual(db.list_entries()[0]["description"], "Design")
        self.assertEqual(db.get_active_session()["description"], "Typesetting")

    def test_duplicate_project_does_not_lock_the_database(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.add_project(" General  ")
        other = self.connect()
        other.add_project("Editorial")
        self.assertEqual(len(self.db.list_projects()), 2)

    def test_rename_keeps_ledger_and_session_links(self):
        self.db.create_entry(self.project, "Design", self.start, self.end)
        self.db.set_active_session(self.project, "", self.end)
        self.db.rename_project(self.project, "  Editorial ")
        self.assertEqual(self.db.get_active_session()["project_name"], "Editorial")
        self.assertEqual(self.db.list_entries()[0]["project_name"], "Editorial")

    def test_protect_last_project_and_projects_with_work(self):
        with self.assertRaises(ValueError):
            self.db.delete_project(self.project)
        new = self.db.add_project("Shelf")
        self.db.set_active_session(self.project, "Draft", self.start)
        with self.assertRaises(ValueError):
            self.db.delete_project(self.project)
        session = self.db.get_active_session()
        self.db.finish_session(session, self.end)
        with self.assertRaises(ValueError):
            self.db.delete_project(self.project)
        self.db.delete_project(new)
        self.assertEqual(len(self.db.list_projects()), 1)

    def test_a_second_window_cannot_replace_or_finish_the_same_session_twice(self):
        other = self.connect()
        self.db.set_active_session(self.project, "A", self.start)
        session = other.get_active_session()
        with self.assertRaises(ValueError):
            other.set_active_session(self.project, "B", self.start)
        self.db.finish_session(session, self.end)
        with self.assertRaises(ValueError):
            other.finish_session(session, self.end)
        self.assertEqual(len(self.db.list_entries()), 1)
        self.assertEqual(self.db.list_entries()[0]["description"], "A")

    def test_old_window_cannot_stop_a_new_session(self):
        self.db.set_active_session(self.project, "A", self.start)
        old = self.db.get_active_session()
        self.db.finish_session(old, self.end)
        self.db.set_active_session(self.project, "B", self.end)
        with self.assertRaises(ValueError):
            self.db.finish_session(old, self.end + timedelta(hours=1))
        self.assertEqual(self.db.get_active_session()["description"], "B")

    def test_failed_insert_leaves_timer_intact(self):
        self.db.set_active_session(self.project, "Proof", self.start)
        self.db.conn.executescript("""
            CREATE TRIGGER reject_insert BEFORE INSERT ON entries
            BEGIN SELECT RAISE(FAIL, 'Simulate a failed write'); END;
        """)
        session = self.db.get_active_session()
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.finish_session(session, self.end)
        self.assertEqual(self.db.get_active_session(), session)
        self.assertEqual(self.db.list_entries(), [])

    def test_wall_clock_rollback_keeps_session(self):
        self.db.set_active_session(self.project, "Test", self.end)
        session = self.db.get_active_session()
        with self.assertRaises(ValueError):
            self.db.finish_session(session, self.start)
        self.assertEqual(self.db.get_active_session(), session)

    def test_edit_move_and_delete(self):
        new = self.db.add_project("Document")
        entry = self.db.create_entry(self.project, "A", self.start, self.end)
        self.db.update_entry(entry, new, "B", self.start, self.end + timedelta(seconds=1))
        row = self.db.list_entries()[0]
        self.assertEqual((row["project_id"], row["description"], row["duration_seconds"]),
                         (new, "B", 2701))
        self.db.delete_entry(entry)
        with self.assertRaises(ValueError):
            self.db.update_entry(entry, new, "B", self.start, self.end)
        self.assertEqual(self.db.list_entries(), [])

    def test_duration_matches_stored_precision(self):
        start = self.start.replace(microsecond=999999)
        self.db.create_entry(self.project, "", start, self.start + timedelta(seconds=1))
        self.assertEqual(self.db.list_entries()[0]["duration_seconds"], 1)
        with self.assertRaises(ValueError):
            self.db.create_entry(self.project, "", self.end, self.end)

    def test_ledger_filters_by_start_day_inclusively(self):
        self.db.create_entry(self.project, "Past", self.start, self.end)
        self.db.create_entry(self.project, "New", self.end, self.end + timedelta(seconds=10))
        self.assertEqual([r["description"] for r in self.db.list_entries(to_date=self.start.date())],
                         ["Past"])
        self.assertEqual([r["description"] for r in self.db.list_entries(from_date=self.end.date())],
                         ["New"])

    def test_totals_are_the_same_before_and_after_stopping_at_new_year(self):
        self.db.set_active_session(self.project, "", self.start)
        running = Totals.load(self.db, self.end.date()).with_timer(self.start, self.end)
        self.db.finish_session(self.db.get_active_session(), self.end)
        self.assertEqual(running, Totals.load(self.db, self.end.date()))
        self.assertEqual(running.month, 15 * 60)
        self.assertEqual(running.days, (0, 0, 0, 1800, 900, 0, 0))
        self.assertEqual(Totals.load(self.db, date(2026, 12, 31)).month, 1800)

    def test_multiple_midnights(self):
        start = datetime(2026, 3, 1, 8)
        end = datetime(2026, 3, 3, 8)
        self.db.create_entry(self.project, "", start, end)
        totals = Totals.load(self.db, end.date())
        self.assertEqual(totals.month, 48 * 3600)
        self.assertEqual(totals.days, (86400, 28800, 0, 0, 0, 0, 0))
