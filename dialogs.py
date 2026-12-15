"""Editors for a ledger row, date range and project list."""
from __future__ import annotations

import sqlite3
import tkinter as tk
from datetime import timedelta
from tkinter import messagebox

import widgets as ui
from database import DATETIME_FMT
from ledger import DAY, DateRange, brief, month_bounds, parse_stamp


class Dialog(tk.Toplevel):
    def __init__(self, app, title):
        super().__init__(app, bg=ui.PAPER)
        self.withdraw()
        self.app = app
        self.title(title + "  ·  Half Past")
        self.transient(app)
        self.resizable(False, False)
        self.body = ui.frame(self)
        self.body.pack(padx=26, pady=22, fill="both", expand=True)
        ui.label(self.body, title, ui.SERIF, 28, bold=True).pack(anchor="w")
        ui.rule(self.body, ui.INK, 2).pack(fill="x", pady=(10, 4))
        self.error = tk.StringVar(self)
        self.bind("<Escape>", lambda _: self.destroy())

    def show(self, focus):
        ui.label(self.body, textvariable=self.error, color=ui.RED,
                 wraplength=420, justify="left").pack(anchor="w", pady=(8, 0))
        self.update_idletasks()
        x = self.app.winfo_rootx() + (self.app.winfo_width() - self.winfo_reqwidth()) // 2
        y = self.app.winfo_rooty() + (self.app.winfo_height() - self.winfo_reqheight()) // 2
        self.geometry(f"+{max(0, x)}+{max(0, y)}")
        self.deiconify()
        self.wait_visibility()
        self.grab_set()
        focus.focus_set()

    def field(self, text, value):
        ui.label(self.body, text, bold=True).pack(anchor="w", pady=(12, 4))
        widget = ui.entry(self.body, value, 43)
        widget.pack(fill="x")
        return widget

    def actions(self, action):
        controls = ui.frame(self.body)
        controls.pack(fill="x", pady=(18, 0))
        ui.button(controls, action, self.save, "Ink").pack(side="right")
        ui.button(controls, "Cancel", self.destroy).pack(side="right", padx=(0, 8))
        self.bind("<Control-s>", lambda _: self.save())
        self.bind("<Return>", self._submit)

    def _submit(self, event):
        if event.widget.winfo_class() not in ("TButton", "TCombobox"):
            self.save()


class EntryDialog(Dialog):
    def __init__(self, app, row=None):
        super().__init__(app, "Edit entry" if row else "Add entry")
        self.row = row
        now = app.now()
        self.project = tk.StringVar(self, row["project_name"] if row else app.project.get())
        self.task = tk.StringVar(self, row["description"] if row else "")
        self.start = tk.StringVar(self, row["start_time"] if row else
                                  (now - timedelta(hours=1)).strftime(DATETIME_FMT))
        self.end = tk.StringVar(self, row["end_time"] if row else now.strftime(DATETIME_FMT))
        task = self.field("Task", self.task)
        ui.label(self.body, "Project", bold=True).pack(anchor="w", pady=(12, 4))
        ui.choice(self.body, self.project, app.projects).pack(fill="x")
        self.field("Start", self.start)
        self.field("End", self.end)
        self.preview = ui.label(self.body, color=ui.MUTED)
        self.preview.pack(anchor="w", pady=(10, 0))
        for value in (self.start, self.end):
            value.trace_add("write", self._duration)
        self._duration()
        self.actions("Save changes" if row else "Save entry")
        self.show(task)

    def _duration(self, *_):
        try:
            diff = (parse_stamp(self.end.get()) - parse_stamp(self.start.get())).total_seconds()
            text = "Duration   " + brief(int(diff)) if diff > 0 else "End must be after start."
        except ValueError:
            text = "Use YYYY-MM-DD HH:MM or include seconds."
        self.preview.configure(text=text)

    def save(self):
        try:
            values = (self.app.projects[self.project.get()], self.task.get(),
                      parse_stamp(self.start.get()), parse_stamp(self.end.get()))
            if self.row:
                entry_id = self.row["id"]
                self.app.db.update_entry(entry_id, *values)
            else:
                entry_id = self.app.db.create_entry(*values)
        except (ValueError, sqlite3.Error) as exc:
            self.error.set(str(exc))
            return
        self.destroy()
        self.app.reload(entry_id)


class DatesDialog(Dialog):
    def __init__(self, app):
        super().__init__(app, "Filter time log")
        self.start = tk.StringVar(self, str(app.dates.start or ""))
        self.end = tk.StringVar(self, str(app.dates.end or ""))
        presets = ui.frame(self.body)
        presets.pack(fill="x", pady=(14, 0))
        today = app.now().date()
        monday = today - today.weekday() * DAY
        for text, value in (("All dates", DateRange()), ("Today", DateRange(today, today)),
                            ("Week", DateRange(monday, monday + 6 * DAY)),
                            ("Month", DateRange(*month_bounds(today)))):
            ui.button(presets, text, lambda dates=value: self.apply(dates), "Line").pack(
                side="left", padx=(0, 6))
        first = self.field("From", self.start)
        self.field("Through", self.end)
        ui.label(self.body, "Use YYYY-MM-DD. Leave either end blank for no limit.",
                 color=ui.MUTED, size=14).pack(anchor="w", pady=(10, 0))
        self.actions("Apply dates")
        self.show(first)

    def save(self):
        try:
            self.apply(DateRange.parse(self.start.get(), self.end.get()))
        except ValueError as exc:
            self.error.set(str(exc))

    def apply(self, dates):
        self.app.dates = dates
        self.destroy()
        self.app.reload()


class ProjectsDialog(Dialog):
    def __init__(self, app):
        super().__init__(app, "Projects")
        self.name = tk.StringVar(self)
        self.selected = tk.StringVar(self, app.project.get())
        name_entry = self.field("New project", self.name)
        name_entry.bind("<Return>", lambda _: self.add())
        ui.button(self.body, "+  Add project", self.add, "Ink").pack(anchor="e", pady=(8, 16))
        ui.rule(self.body).pack(fill="x")
        ui.label(self.body, "Existing project", bold=True).pack(anchor="w", pady=(14, 4))
        self.combo = ui.choice(self.body, self.selected, app.projects)
        self.combo.pack(fill="x")
        self.new_name = tk.StringVar(self, self.selected.get())
        self.combo.bind("<<ComboboxSelected>>", lambda _: self.new_name.set(self.selected.get()))
        self.field("Project name", self.new_name).bind("<Return>", lambda _: self.rename())
        controls = ui.frame(self.body)
        controls.pack(fill="x", pady=(12, 0))
        ui.button(controls, "Delete…", self.remove).pack(side="left")
        ui.button(controls, "Rename", self.rename, "Line").pack(side="right")
        ui.button(self.body, "Done", self.destroy, "Ink").pack(anchor="e", pady=(18, 0))
        self.show(name_entry)

    def _change(self, operation, preferred=None):
        try:
            operation()
        except sqlite3.IntegrityError:
            self.error.set("This project name is already in use.")
            return
        except (sqlite3.Error, ValueError) as exc:
            self.error.set(str(exc))
            return
        self.error.set("")
        self.app.reload(preferred=preferred)
        self.combo.configure(values=list(self.app.projects))
        self.selected.set(preferred or self.app.project.get())
        self.new_name.set(self.selected.get())
        self.name.set("")

    def add(self):
        name = self.name.get().strip()
        self._change(lambda: self.app.db.add_project(name), name)

    def rename(self):
        name = self.new_name.get().strip()
        current = self.app.projects[self.selected.get()]
        self._change(lambda: self.app.db.rename_project(current, name), name)

    def remove(self):
        current = self.selected.get()
        if messagebox.askyesno("Delete project", f"Delete “{current}”?", parent=self):
            self._change(lambda: self.app.db.delete_project(self.app.projects[current]))
