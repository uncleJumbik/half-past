"""Half Past desktop shell and event handlers."""
from __future__ import annotations

import sqlite3
import tkinter as tk
from datetime import datetime, timedelta
from pathlib import Path
from tkinter import filedialog, messagebox

import widgets as ui
from database import TimeTrackerDB
from dialogs import DatesDialog, EntryDialog, ProjectsDialog
from ledger import DateRange, Totals, brief, export, select
from time_log import TimeLog


class TimeTrackerApp(tk.Tk):
    def __init__(self, db_path: Path, now=datetime.now):
        super().__init__()
        self.now = now
        self.title("Half Past")
        self.geometry(f"{min(1200, self.winfo_screenwidth()-60)}x{min(784, self.winfo_screenheight()-100)}")
        self.minsize(910, 610)
        ui.configure(self)
        self.icon = ui.mark(self, 32)
        self.iconphoto(True, self.icon)
        self.db = TimeTrackerDB(db_path)
        self.project = tk.StringVar(self)
        self.task = tk.StringVar(self)
        self.search = tk.StringVar(self)
        self.dates = DateRange()
        self.session = None
        self.sort_column = "start_time"
        self.descending = True
        self._layout()
        self.reload()
        self._tick()
        self.bind("<Control-f>", self.focus_search)
        self.bind("<Control-s>", lambda _: EntryDialog(self))
        self.bind("<Control-n>", lambda _: EntryDialog(self))
        self.bind("<Control-p>", lambda _: ProjectsDialog(self))
        self.bind("<Control-e>", lambda _: self.export_csv())
        # Handle this accelerator before widget-specific Return actions
        # (activate a button, edit a row, submit a task). Exclude dialogs.
        self.bind_class("TimerShortcut", "<Control-Return>", self._toggle_key)
        self._attach_shortcuts(self)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def _layout(self):
        page = ui.frame(self)
        page.pack(expand=True, fill="both", padx=24, pady=(8, 10))
        heading = ui.frame(page)
        heading.pack(fill="x", pady=(0, 9))
        self.logo = ui.mark(heading, 36)
        ui.label(heading, image=self.logo).pack(side="left", padx=(4, 12))
        ui.label(heading, "Half Past", ui.SERIF, 42, True).pack(side="left")
        ui.button(heading, "Export CSV", self.export_csv, icon="export").pack(side="right")
        ui.button(heading, "Projects", lambda: ProjectsDialog(self), icon="folder").pack(
            side="right", padx=14)
        ui.rule(page, ui.INK, 2).pack(fill="x")

        self.instruments = area = ui.frame(page)
        area.pack(fill="x", pady=14)
        area.configure(height=290)
        area.columnconfigure(0, weight=62, uniform="half")
        area.columnconfigure(2, weight=38, uniform="half")
        area.rowconfigure(0, weight=1)
        area.grid_propagate(False)
        self.bind("<Configure>", self._size)
        left = ui.frame(area)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 18))
        self.face = ui.TimerFace(left)
        self.face.pack(expand=True, fill="both")
        controls = ui.frame(left)
        controls.pack(fill="x", pady=(8, 4))
        controls.columnconfigure(0, weight=2, uniform="timer")
        controls.columnconfigure(1, weight=3, uniform="timer")
        self.combo = ui.choice(controls, self.project)
        self.combo.grid(row=0, column=0, sticky="nsew")
        self.task_entry = ui.entry(controls, self.task)
        self.task_entry.grid(row=0, column=1, sticky="nsew", padx=12)
        self.task_entry.bind("<Return>", self._toggle_key)
        self.toggle_button = ui.button(controls, "Start timer", self.toggle, "Red", width=14)
        self.toggle_button.grid(row=0, column=2, sticky="nsew")
        self.task_hint = self._hint(self.task_entry, self.task, "Task description")
        tk.Frame(area, bg=ui.INK, width=1).grid(row=0, column=1, sticky="ns")
        self.week = ui.Week(area, self.filter_day)
        self.week.grid(row=0, column=2, sticky="nsew", padx=(22, 0))

        ui.rule(page, ui.INK, 2).pack(fill="x", pady=(0, 12))
        toolbar = ui.frame(page)
        toolbar.pack(fill="x", pady=(0, 10))
        ui.label(toolbar, "Time log", ui.SERIF, 33, True).pack(side="left", padx=5)
        ui.button(toolbar, "＋  Add entry", lambda: EntryDialog(self), "Ink").pack(side="right")
        self.date_button = ui.button(toolbar, "All dates  ▾", lambda: DatesDialog(self), "Line")
        self.date_button.pack(side="right", padx=14)
        self.search_entry = ui.entry(toolbar, self.search, 22)
        self.search_entry.pack(side="right")
        self._hint(self.search_entry, self.search, "Search", icon="search")
        self.search_entry.bind("<Escape>", lambda _: self.search.set(""))
        self.search.trace_add("write", lambda *_: self._filter())

        self.log = TimeLog(page, self._sort, lambda row: EntryDialog(self, row),
                           self.delete_entry, self.restart)
        self.log.pack(fill="both", expand=True)
        ui.rule(page, ui.INK, 2).pack(fill="x")
        footer = ui.frame(page)
        footer.pack(fill="x", pady=(9, 0), padx=6)
        self.count = ui.label(footer, face=ui.SERIF, size=17)
        self.count.pack(side="left")
        self.total = ui.label(footer, size=17, bold=True)
        self.total.pack(side="right")

    def _size(self, event):
        if event.widget is self:
            self.instruments.configure(height=max(237, min(335, round(event.height * .372))))

    @staticmethod
    def _hint(field, variable, placeholder, icon=None):
        hint = ui.label(field, placeholder, color=ui.MUTED)
        hint.configure(bg=ui.WHITE, cursor="xterm", anchor="w")
        if icon:
            hint.glyph = ui.glyph(hint, icon)
            hint.configure(image=hint.glyph, compound="left", text="  " + placeholder)
        hint.bind("<Button-1>", lambda _: field.focus_set())

        def update(*_):
            if variable.get() or field.focus_get() == field or field.instate(["readonly"]):
                hint.place_forget()
            else:
                hint.place(x=11, rely=.5, anchor="w", relwidth=1, width=-20)

        field.bind("<FocusIn>", lambda _: hint.place_forget())
        field.bind("<FocusOut>", update)
        variable.trace_add("write", update)
        update()
        return update

    def _tick(self):
        if self.now().date() != self.day:
            self.reload()
        else:
            self._redraw()
        self.tick_job = self.after(1000, self._tick)

    def _redraw(self):
        now = self.now().replace(microsecond=0)
        self.face.tick(now, self.start)
        self.week.update_totals(self.totals.with_timer(self.start, now), now.weekday())

    def reload(self, focus_id=None, preferred=None):
        self.projects = {row["name"]: row["id"] for row in self.db.list_projects()}
        self.combo.configure(values=list(self.projects))
        previous = self.session
        self.session = self.db.get_active_session()
        if self.session:
            self.start = datetime.fromisoformat(self.session["start_time"])
            self.project.set(self.session["project_name"])
            self.task.set(self.session["description"])
            self.combo.configure(state="disabled")
            self.task_entry.configure(state="readonly")
            self.toggle_button.configure(text="■   Stop & save")
        else:
            self.start = None
            if previous:
                self.task.set("")
            self.combo.configure(state="readonly")
            self.task_entry.configure(state="normal")
            project = preferred or self.project.get()
            self.project.set(project if project in self.projects else next(iter(self.projects)))
            self.toggle_button.configure(text="▶   Start timer")
        self.task_hint()
        self.date_button.configure(text=self.dates.label() + "   ▾")
        self.entries = self.db.list_entries(self.dates.start, self.dates.end)
        self._filter(focus_id)
        self.day = self.now().date()
        self.totals = Totals.load(self.db, self.day)
        self._redraw()

    def _filter(self, focus_id=None):
        self.visible = select(self.entries, self.search.get(), self.sort_column, self.descending)
        count = len(self.visible)
        filtered = self.search.get().strip() or self.dates != DateRange()
        self.log.empty = ("No matching entries. Try a different date or search." if filtered else
                          "Start the timer or add an entry to begin your time log.")
        self.log.set_rows(self.visible, self.sort_column, self.descending, focus_id)
        self.count.configure(text=f"{count} " + ("entry" if count == 1 else "entries"))
        total = sum(row["duration_seconds"] for row in self.visible)
        self.total.configure(text="Total   " + brief(total))

    def focus_search(self, _event):
        self.search_entry.focus_set()
        self.search_entry.selection_range(0, tk.END)
        return "break"

    def filter_day(self, index):
        day = self.day + timedelta(days=index - self.day.weekday())
        self.dates = DateRange() if self.dates == DateRange(day, day) else DateRange(day, day)
        self.reload()

    def _sort(self, name):
        if self.sort_column == name:
            self.descending = not self.descending
        else:
            self.sort_column = name
            self.descending = name.endswith(("_time", "_seconds"))
        self._filter()

    def _attach_shortcuts(self, widget):
        widget.bindtags(("TimerShortcut", *widget.bindtags()))
        for child in widget.winfo_children():
            self._attach_shortcuts(child)

    def _toggle_key(self, _event):
        self.toggle()
        return "break"

    def toggle(self):
        if self.session:
            self.stop_session()
        else:
            self.start_session()

    def start_session(self):
        try:
            self.db.set_active_session(self.projects[self.project.get()], self.task.get(), self.now())
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Could not start the timer", str(exc), parent=self)
        self.reload()

    def stop_session(self):
        now = self.now().replace(microsecond=0)
        if now == self.start:
            now += timedelta(seconds=1)
        try:
            entry_id = self.db.finish_session(self.session, now)
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Could not save this session", str(exc), parent=self)
            self.reload()
            return False
        self.reload(entry_id)
        return True

    def restart(self, row):
        if self.session:
            messagebox.showinfo("Timer running", "Stop the current timer first.", parent=self)
            return
        self.project.set(row["project_name"])
        self.task.set(row["description"])
        self.start_session()

    def delete_entry(self, row):
        title = row["description"] or row["project_name"]
        if messagebox.askyesno("Delete entry", f"Delete “{title}” from {row['start_time']}?", parent=self):
            try:
                self.db.delete_entry(row["id"])
            except (ValueError, sqlite3.Error) as exc:
                messagebox.showerror("Could not delete the entry", str(exc), parent=self)
            self.reload()

    def export_csv(self):
        if not self.visible:
            messagebox.showinfo("Export CSV", "No completed entries in this view.", parent=self)
            return
        filename = filedialog.asksaveasfilename(
            parent=self, title="Export time log", defaultextension=".csv",
            filetypes=[("CSV", "*.csv")], initialfile="half-past.csv",
        )
        if filename:
            try:
                path = Path(filename)
                if path.suffix.casefold() != ".csv" or (
                    path.exists() and path.samefile(self.db.db_path)
                ):
                    raise ValueError("Choose a CSV file separate from the database.")
                export(path, self.visible)
            except (ValueError, OSError) as exc:
                messagebox.showerror("Could not export time log", str(exc), parent=self)

    def on_close(self):
        if self.session:
            decision = messagebox.askyesnocancel(
                "Timer running", "Stop and save this session before closing?\n\n"
                "Choose No to keep the timer running while Half Past is closed.", parent=self,
            )
            if decision is None or (decision and not self.stop_session()):
                return
        self.after_cancel(self.tick_job)
        self.db.close()
        self.destroy()
