"""Exercise actual Tk controls with an isolated time log.

These tests need a display. Use xvfb-run on headless Linux hosts.
"""
import csv
import os
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app import TimeTrackerApp
from dialogs import DatesDialog, EntryDialog, ProjectsDialog
from ledger import DateRange
from time_log import HEADER, ROW


@unittest.skipUnless(os.environ.get("HALF_PAST_TEST_UI") == "1", "set HALF_PAST_TEST_UI=1 to run Tk")
class WindowTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "test.db"
        self.now = datetime(2026, 11, 23, 12, 0)
        self.errors = []
        self.launch()
        self.addCleanup(self.close)

    def launch(self):
        self.app = TimeTrackerApp(self.db, now=lambda: self.now)
        self.app.report_callback_exception = lambda _, value, tb: self.errors.append(value)
        self.app.update()

    def close(self):
        with patch("app.messagebox.askyesnocancel", return_value=False):
            self.app.on_close()
        if self.errors:
            raise self.errors[0]

    def test_project_rename_start_keep_running_reopen_and_stop(self):
        projects = ProjectsDialog(self.app)
        projects.name.set("Paper")
        projects.add()
        projects.new_name.set("Fieldwork")
        projects.rename()
        projects.destroy()
        self.assertEqual(self.app.project.get(), "Fieldwork")
        self.app.task.set("Maps")
        self.app.toggle_button.invoke()
        self.assertTrue(self.app.task_entry.instate(["readonly"]))
        self.close()
        self.now += timedelta(minutes=45)
        self.launch()
        self.assertEqual(self.app.task.get(), "Maps")
        self.assertEqual(self.app.week.values[0].days[0], 2700)
        self.app.toggle_button.invoke()
        self.assertEqual(self.app.visible[0]["duration_seconds"], 2700)
        self.assertEqual(self.app.visible[0]["project_name"], "Fieldwork")
        self.assertEqual(self.app.week.values[0].days[0], 2700)
        self.assertIsNone(self.app.db.get_active_session())

    def test_manual_edit_filter_search_export_and_delete(self):
        dialog = EntryDialog(self.app)
        dialog.task.set("First page")
        dialog.start.set("2026-11-23 13:15")
        dialog.save()
        self.assertTrue(dialog.error.get())
        self.assertEqual(self.app.entries, [])
        dialog.start.set("2026-11-23 11:15")
        dialog.save()
        dialog = EntryDialog(self.app, self.app.visible[0])
        dialog.task.set("Paper")
        dialog.save()
        previous = EntryDialog(self.app)
        previous.task.set("Cover")
        previous.start.set("2026-11-22 09:00")
        previous.end.set("2026-11-22 09:30")
        previous.save()
        self.assertEqual(len(self.app.visible), 2)
        dates = DatesDialog(self.app)
        dates.start.set("2026-11-24")
        dates.end.set("2026-11-23")
        dates.save()
        self.assertTrue(dates.error.get())
        dates.start.set("2026-11-23")
        dates.save()
        self.assertEqual(len(self.app.visible), 1)
        self.app.search.set("cover")
        self.assertEqual(len(self.app.visible), 0)
        self.app.search.set("Pap")
        self.assertEqual(len(self.app.visible), 1)
        destination = self.db.with_suffix(".csv")
        with patch("app.filedialog.asksaveasfilename", return_value=str(destination)):
            self.app.export_csv()
        with destination.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([row["description"] for row in rows], ["Paper"])
        with patch("app.messagebox.askyesno", return_value=True):
            self.app.delete_entry(self.app.visible[0])
        self.assertEqual(self.app.visible, [])
        self.assertEqual(len(self.app.db.list_entries()), 1)

    def test_log_scroll_select_sort_and_day_click(self):
        for i in range(25):
            self.app.db.create_entry(1, f"Note {i:02}", self.now + timedelta(minutes=i),
                                     self.now + timedelta(minutes=i+1))
        self.app.reload()
        self.app.geometry("910x610")
        self.app.update()
        log = self.app.log
        log.view.event_generate("<Button-1>", x=40, y=10)
        self.assertEqual(self.app.visible[0]["description"], "Note 00")
        log._by(4)
        log.view.event_generate("<Button-1>", x=40, y=HEADER+ROW+4)
        self.assertEqual(log.selected, 5)
        self.app.week.event_generate("<Button-1>", x=50, y=80)
        self.assertEqual(self.app.dates, DateRange(self.now.date(), self.now.date()))
        self.app.week.event_generate("<Button-1>", x=50, y=80)
        self.assertEqual(self.app.dates, DateRange())
        self.app.restart(self.app.visible[0])
        self.assertEqual(self.app.session["description"], "Note 00")

    def test_failed_stop_keeps_window_and_timer(self):
        self.app.start_session()
        self.now -= timedelta(minutes=1)
        with patch("app.messagebox.askyesnocancel", return_value=True), \
                patch("app.messagebox.showerror") as error:
            self.app.on_close()
            error.assert_called_once()
        self.assertIsNotNone(self.app.db.get_active_session())
        self.assertTrue(self.app.winfo_exists())

    def test_ctrl_enter_in_task_field_toggles_only_once(self):
        self.app.task_entry.focus_force()
        self.app.update()
        self.app.task_entry.event_generate("<Control-Return>")
        self.app.update()
        self.assertIsNotNone(self.app.db.get_active_session())
        self.assertEqual(self.app.db.list_entries(), [])
        self.app.toggle_button.focus_force()
        self.app.update()
        self.now += timedelta(minutes=3)
        self.app.toggle_button.event_generate("<Control-Return>")
        self.app.update()
        self.assertIsNone(self.app.db.get_active_session())
        self.assertEqual(self.app.db.list_entries()[0]["duration_seconds"], 180)

    def test_midnight_without_restarting(self):
        self.now = datetime(2026, 11, 23, 23, 59, 40)
        self.app.start_session()
        self.now += timedelta(minutes=2)
        self.app.after_cancel(self.app.tick_job)
        self.app._tick()
        self.assertEqual(self.app.day, self.now.date())
        self.assertEqual(self.app.week.values[0].days[:2], (20, 100))
        self.assertEqual(self.app.week.values[1], 1)
