"""A keyboard-navigable ledger. Only paint the visible window into the data."""
from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import font, ttk

import widgets as ui
from ledger import clock

COLUMNS = (
    ("description", "Task"), ("project_name", "Project"), ("start_time", "Start"),
    ("end_time", "End"), ("duration_seconds", "Duration"),
)
COLORS = ("#8d6a53", ui.RED, "#256dac", "#b78012", "#348164", "#754e9c")
ROW = 39
HEADER = 34


def clipped(text: str, face: font.Font, width: int) -> str:
    text = " ".join(text.splitlines())
    if face.measure(text) <= width:
        return text
    left, right = 0, len(text)
    while right - left > 1:
        mid = (left + right) // 2
        if face.measure(text[:mid] + "…") <= width:
            left = mid
        else:
            right = mid
    return text[:left] + "…"


class TimeLog(tk.Frame):
    def __init__(self, parent, sort, edit, delete, restart):
        super().__init__(parent, bg=ui.PAPER)
        self.sort = sort
        self.edit = edit
        self.remove = delete
        self.restart = restart
        self.rows = []
        self.empty = ""
        self.selected = None
        self.offset = 0
        self.column = "start_time"
        self.desc = True
        self.font = font.Font(family=ui.SERIF, size=-16)
        self.mono = font.Font(family=ui.MONO, size=-18, weight="bold")
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self._scroll)
        self.view = tk.Canvas(self, width=1, height=1, bg=ui.PAPER, takefocus=True,
                              highlightthickness=0)
        self.view.pack(side="left", fill="both", expand=True)
        self.view.bind("<Configure>", self._paint)
        self.view.bind("<FocusIn>", self._focus)
        self.view.bind("<FocusOut>", self._paint)
        self.view.bind("<Button-1>", self._click)
        self.view.bind("<Button-3>", self._click)
        self.view.bind("<Double-Button-1>", self._open)
        self.view.bind("<Motion>", self._cursor)
        self.view.bind("<MouseWheel>", lambda e: self._by(-3 if e.delta > 0 else 3))
        self.view.bind("<Button-4>", lambda _: self._by(-3))
        self.view.bind("<Button-5>", lambda _: self._by(3))
        self.view.bind("<Return>", lambda _: self._action(self.edit))
        self.view.bind("<Delete>", lambda _: self._action(self.remove))
        self.view.bind("<Shift-F10>", lambda _: self._menu())
        self.popup = tk.Menu(self, tearoff=False)
        self.popup.add_command(label="Edit entry…", command=lambda: self._action(self.edit))
        self.popup.add_command(label="Start this task again", command=lambda: self._action(self.restart))
        self.popup.add_separator()
        self.popup.add_command(label="Delete entry…", command=lambda: self._action(self.remove))
        for key in ("Up", "Down", "Home", "End", "Prior", "Next"):
            self.view.bind("<" + key + ">", self._move)

    @property
    def limit(self):
        return max(1, (self.view.winfo_height() - HEADER) // ROW)

    def set_rows(self, rows, column, descending, focus_id=None):
        self.rows = rows
        self.column, self.desc = column, descending
        self.selected = next((i for i, row in enumerate(rows) if row["id"] == focus_id), None)
        self.offset = 0
        self._show()

    def _focus(self, event):
        if self.selected is None and self.rows:
            self.selected = self.offset
        self._paint()

    def _move(self, event):
        if not self.rows:
            return
        current = self.selected if self.selected is not None else self.offset
        idx = {"Up": current - 1, "Down": current + 1, "Home": 0, "End": len(self.rows)-1,
               "Prior": current - self.limit, "Next": current + self.limit}[event.keysym]
        self.selected = min(len(self.rows)-1, max(0, idx))
        self._show()

    def _show(self):
        if self.selected is not None:
            self.offset = max(self.selected - self.limit + 1, min(self.offset, self.selected))
        self._paint()

    def _scroll(self, kind, value, units=None):
        if kind == "moveto":
            self.offset = round(float(value) * len(self.rows))
            self._paint()
        else:
            self._by(int(value) * (self.limit if units == "pages" else 1))

    def _by(self, amount):
        self.offset += amount
        self._paint()

    def _cursor(self, event):
        action = event.x >= self.view.winfo_width() - 42 or event.y < HEADER
        self.view.configure(cursor="hand2" if action else "")

    def _click(self, event):
        if event.y < HEADER:
            for i, (name, _) in enumerate(COLUMNS):
                if event.x < self.edges[i+1]:
                    self.sort(name)
                    return
            return
        index = (event.y - HEADER) // ROW + self.offset
        if index < len(self.rows):
            self.selected = index
            self.view.focus_set()
            self._paint()
            if event.num == 3 or event.x >= self.view.winfo_width() - 42:
                self._menu(event)

    def _open(self, event):
        index = (event.y - HEADER) // ROW + self.offset
        if event.y >= HEADER and index == self.selected:
            self._action(self.edit)

    def _action(self, callback):
        if self.selected is not None:
            callback(self.rows[self.selected])

    def _menu(self, event=None):
        if self.selected is None:
            return
        x = event.x_root if event else self.winfo_rootx() + self.winfo_width() - 80
        y = event.y_root if event else self.winfo_rooty() + HEADER + (self.selected-self.offset)*ROW
        self.popup.tk_popup(x, y)

    def _paint(self, _event=None):
        c = self.view
        w, h = c.winfo_width(), c.winfo_height()
        if w < 100:
            return
        c.delete("all")
        n, limit = len(self.rows), self.limit
        self.offset = max(0, min(self.offset, n - limit))
        if n > limit:
            self.bar.pack(side="right", fill="y")
            self.bar.set(self.offset/n, (self.offset+limit)/n)
        else:
            self.bar.pack_forget()

        self.edges = [round(w * fraction) + 7 for fraction in (0, .224, .407, .617, .823, .959)]
        for x, (key, name) in zip(self.edges, COLUMNS):
            arrow = (" ↓" if self.desc else " ↑") if self.column == key else ""
            c.create_text(x, HEADER//2, anchor="w", fill=ui.INK, text=name + arrow,
                          font=(ui.SANS, -16, "bold"))
        c.create_line(0, HEADER-1, w, HEADER-1, fill=ui.INK)
        if not self.rows:
            c.create_text(w//2, (h+HEADER)//2, text=self.empty, fill=ui.MUTED,
                          font=(ui.SERIF, -19))
            return

        for i, row in enumerate(self.rows[self.offset:self.offset+limit]):
            y = HEADER + i * ROW
            if self.selected == self.offset+i:
                c.create_rectangle(0, y, w, y+ROW, fill=ui.TINT, outline="")
                if self.focus_get() == c:
                    c.create_rectangle(0, y, 3, y+ROW, fill=ui.RED, outline="")
            mid = y + ROW//2
            c.create_line(0, y+ROW-1, w, y+ROW-1, fill=ui.RULE)
            x = self.edges[1]
            color = COLORS[(row["project_id"]-1) % len(COLORS)]
            c.create_oval(x, mid-5, x+10, mid+5, fill=color, outline="")
            for j, (name, _) in enumerate(COLUMNS):
                x = self.edges[j] + (20 if j == 1 else 0)
                text = row[name] or "Untitled task"
                face = self.font
                if name.endswith("_time"):
                    stamp = datetime.fromisoformat(text)
                    text = stamp.strftime("%d %b %Y, %H:%M")
                elif name == "duration_seconds":
                    face = self.mono
                    text = clock(row[name])
                c.create_text(x, mid, anchor="w", text=clipped(text, face, self.edges[j+1]-x-12),
                              font=face, fill=ui.INK)
            for x in (w-30, w-23, w-16):
                c.create_oval(x-1, mid-1, x+1, mid+1, fill=ui.INK, outline=ui.INK)
