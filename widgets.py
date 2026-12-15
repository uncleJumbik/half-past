"""Half Past's paper, type, controls and live instruments."""
from __future__ import annotations

import math
import tkinter as tk
from datetime import datetime
from tkinter import font, ttk

from ledger import Totals, brief, clock

PAPER = "#f8f6f0"
INK = "#1d1c19"
RED = "#d33c20"
MUTED = "#67645e"
RULE = "#bbb7af"
TINT = "#ece9df"
WHITE = "#fffefa"
SERIF = "Georgia"
SANS = "Segoe UI"
MONO = "Consolas"


def configure(root):
    global SERIF, SANS, MONO
    available = set(font.families(root))
    if SERIF not in available:
        SERIF = "DejaVu Serif" if "DejaVu Serif" in available else "Times"
    if SANS not in available:
        SANS = "DejaVu Sans" if "DejaVu Sans" in available else "Helvetica"
    if MONO not in available:
        MONO = "DejaVu Sans Mono" if "DejaVu Sans Mono" in available else "Courier"

    style = ttk.Style(root)
    style.theme_use("clam")
    root.configure(background=PAPER)
    root.option_add("*TCombobox*Listbox.font", (SANS, -15))
    root.option_add("*TCombobox*Listbox.background", WHITE)
    root.option_add("*TCombobox*Listbox.selectBackground", INK)
    for name in ("TCombobox", "TEntry"):
        style.configure(name, background=PAPER, padding=(9, 6), fieldbackground=WHITE,
                        bordercolor=MUTED, lightcolor=WHITE, darkcolor=WHITE, arrowcolor=INK)
        style.map(name, fieldbackground=[("disabled", TINT), ("readonly", TINT)],
                  foreground=[("disabled", MUTED), ("readonly", INK)],
                  selectbackground=[("readonly", TINT), ("focus", INK)],
                  selectforeground=[("readonly", INK), ("focus", WHITE)],
                  bordercolor=[("focus", RED), ("disabled", RULE)])
    for name, bg, fg, hover in (
        ("Ink", INK, WHITE, "#414039"), ("Red", RED, WHITE, "#ac3018"),
        ("Paper", PAPER, INK, TINT), ("Line", PAPER, INK, TINT),
    ):
        key = name + ".TButton"
        border = MUTED if name == "Line" else bg
        style.configure(key, background=bg, foreground=fg, bordercolor=border, lightcolor=bg,
                        darkcolor=bg, padding=(12, 6), font=(SANS, -15, "bold"), anchor="center",
                        focusthickness=1, focuscolor=fg,
                        relief="solid" if name == "Line" else "flat", width=0)
        style.map(key, background=[("active", hover)], foreground=[("disabled", MUTED)],
                  lightcolor=[("active", hover)], darkcolor=[("active", hover)],
                  bordercolor=[("focus", INK), ("active", hover)])
    style.configure("Vertical.TScrollbar", troughcolor=PAPER, background=TINT, borderwidth=0,
                    bordercolor=PAPER, arrowsize=13, arrowcolor=MUTED)


def frame(parent):
    return tk.Frame(parent, bg=PAPER)


def rule(parent, color=RULE, height=1):
    return tk.Frame(parent, height=height, bg=color)


def label(parent, text="", face=None, size=15, bold=False, color=INK, **options):
    return tk.Label(parent, text=text, bg=PAPER, fg=color, padx=0, pady=0,
                    font=(face or SANS, -size, "bold" if bold else "normal"), **options)


def button(parent, text, command, style="Paper", icon=None, **kwargs):
    widget = ttk.Button(parent, text=text, command=command, cursor="hand2",
                        style=style + ".TButton", **kwargs)
    if icon:
        widget.glyph = glyph(widget, icon)
        widget.configure(image=widget.glyph, compound="left", text="  " + text)

    def invoke(_):
        widget.invoke()
        return "break"

    widget.bind("<Return>", invoke)
    return widget


def entry(parent, variable, width=16):
    return ttk.Entry(parent, textvariable=variable, font=(SANS, -16), width=width)


def choice(parent, variable, names=()):
    return ttk.Combobox(parent, textvariable=variable, values=list(names),
                        state="readonly", font=(SANS, -16), width=12)


def mark(parent, size):
    image = tk.PhotoImage(master=parent, width=size, height=size)
    for y in range(size):
        x = size - round(math.sqrt(size**2 - (size - y - 0.5)**2))
        image.put(RED, to=(x, y, size, y + 1))
    return image


def glyph(parent, name):
    """Monochrome line icons. Each word describes one row of 16 pixels."""
    rows = {
        "folder": (
            0x0000, 0x7C00, 0x8200, 0x81FE, 0x8001, 0xFFFF, 0x8001, 0x8001,
            0x8001, 0x8001, 0x8001, 0x8001, 0x8001, 0x8001, 0x7FFE, 0x0000,
        ),
        "export": (
            0x7FE0, 0x4020, 0x4030, 0x4028, 0x403E, 0x4002, 0x4102, 0x4102,
            0x4102, 0x4922, 0x4542, 0x4382, 0x4102, 0x4002, 0x4002, 0x7FFE,
        ),
        "search": (
            0x0F80, 0x3060, 0x4010, 0x4010, 0x8008, 0x8008, 0x8008, 0x8008,
            0x8008, 0x4010, 0x4010, 0x3070, 0x0F98, 0x000C, 0x0006, 0x0003,
        ),
    }
    image = tk.PhotoImage(master=parent, width=16, height=16)
    for y, row in enumerate(rows[name]):
        for x in range(16):
            if row & (0x8000 >> x):
                image.put(INK, (x, y))
    return image


class TimerFace(tk.Canvas):
    """The hands show local time. The large figures show elapsed time."""
    def __init__(self, parent):
        super().__init__(parent, bg=PAPER, width=1, height=1, highlightthickness=0)
        self.now = datetime.now()
        self.start = None
        self.bind("<Configure>", self._layout)

    def _point(self, tick, length):
        angle = math.tau * tick / 60
        return (self.cx + self.r * length * math.sin(angle),
                self.cy - self.r * length * math.cos(angle))

    def _layout(self, _event=None):
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        self.r = r = min(width * .169, (height - 12) / 2)
        self.cx, self.cy = x, y = r + 9, height / 2
        self.create_oval(x-r, y-r, x+r, y+r, outline=INK, width=2)
        for i in range(60):
            major = i % 5 == 0
            self.create_line(*self._point(i, .75 if major else .856), *self._point(i, .944),
                             width=5 if i % 15 == 0 else (3 if major else 1), fill=INK)

        self.left = x + r + 28
        self.available = width - self.left - 6
        self.status_y = y - r * .67
        self.digits = font.Font(family=SANS, size=-100)
        self.hours = None
        self.tick(self.now, self.start)

    def tick(self, now: datetime, start: datetime | None):
        self.now, self.start = now, start
        if not hasattr(self, "digits"):
            return
        self.delete("moving")
        elapsed = clock(int((now - start).total_seconds()) if start else 0)
        if self.hours != len(elapsed):
            self.hours = len(elapsed)
            self.digits.configure(size=-100)
            px = min(1.06 * self.r, self.available * 100 / self.digits.measure(elapsed))
            self.digits.configure(size=-max(12, int(px)))

        for tick, length, weight, paint in (
            ((now.hour % 12) * 5 + now.minute / 12, .54, 8, INK),
            (now.minute + now.second / 60, .8, 7, INK),
            (now.second, .86, 2, RED),
        ):
            self.create_line(self.cx, self.cy, *self._point(tick, length), capstyle="round",
                             fill=paint, width=weight, tags="moving")
        x, y = self.cx, self.cy
        self.create_oval(x-8, y-8, x+8, y+8, fill=RED, outline="", tags="moving")
        x, y = self.left, self.status_y
        self.create_oval(x, y-7, x+14, y+7, fill=RED if start else MUTED, outline="", tags="moving")
        if start:
            stamp = start.strftime("%H:%M" if start.date() == now.date() else "%d %b %H:%M")
            status = "RUNNING   ·   SINCE " + stamp
        else:
            status = now.strftime("%A   ·   %d %B").upper()
        self.create_text(x + 25, y, text=status, anchor="w", fill=INK,
                         font=(SANS, -14 if self.available < 350 else -17, "bold"), tags="moving")
        self.create_text(x - 3, self.cy, text=elapsed, font=self.digits, anchor="w",
                         fill=INK, tags="moving")


class Week(tk.Canvas):
    def __init__(self, parent, pick):
        super().__init__(parent, bg=PAPER, width=1, height=1, highlightthickness=0)
        self.values = None
        self.hover = None
        self.pick = pick
        self.bind("<Configure>", lambda _: self._paint())
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda _: self._highlight(None))
        self.bind("<Button-1>", self._click)

    def _index(self, event):
        w = self.winfo_width()
        if 34 <= event.x < w and 54 <= event.y <= self.winfo_height() - 81:
            return (event.x - 34) * 7 // (w - 34)
        return None

    def _motion(self, event):
        self._highlight(self._index(event))

    def _highlight(self, index):
        if index != self.hover:
            self.hover = index
            self.configure(cursor="hand2" if index is not None else "")
            self._paint()

    def _click(self, event):
        index = self._index(event)
        if index is not None:
            self.pick(index)

    def update_totals(self, totals: Totals, today: int):
        if self.values != (totals, today):
            self.values = totals, today
            self._paint()

    def _paint(self):
        if not self.values:
            return
        totals, today = self.values
        w, h = self.winfo_width(), self.winfo_height()
        if w < 100:
            return
        self.delete("all")

        def text(x, y, value, face, size, bold=False, anchor="w", color=INK):
            self.create_text(x, y, text=value, anchor=anchor, fill=color,
                             font=(face, -size, "bold" if bold else "normal"))

        size = min(30, w // 13)
        if self.hover is None:
            text(0, 20, "This week", SERIF, size, True)
            text(w-2, 20, brief(sum(totals.days)), SERIF, size, True, "e")
        else:
            names = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
            text(0, 20, names[self.hover], SERIF, size, True)
            text(w-2, 20, brief(totals.days[self.hover]), SERIF, size, True, "e")
        step = max(1, math.ceil(max(totals.days) / 14400))
        top, bottom = 59, h - 110
        for line in range(5):
            y = bottom - line * (bottom - top) / 4
            text(0, y, f"{line * step}h", SANS, 14)
            self.create_line(34, y, w, y, fill=RULE if line else INK)
        col = (w - 34) / 7
        for i, seconds in enumerate(totals.days):
            x = 34 + col * (i + .5)
            shade = RED if i == today else INK
            if self.hover is not None and i != self.hover:
                shade = RULE
            if seconds:
                y = bottom - max(2, (bottom - top) * seconds / (step * 14400))
                self.create_rectangle(x - col*.36, y, x + col*.36, bottom, fill=shade, outline="")
            text(x, bottom + 17, "MTWTFSS"[i], SANS, 14, i == today, "center", shade)
        for i, (name, value) in enumerate((("Today", totals.days[today]), ("Month", totals.month))):
            y = h - 74 + 35 * i
            self.create_line(0, y, w, y, fill=RULE)
            text(5, y+17, name, SERIF, 18)
            text(w-4, y+17, brief(value), SERIF, 18, anchor="e")
        self.create_line(0, h-4, w, h-4, fill=RULE)
