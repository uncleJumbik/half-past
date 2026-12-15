"""Time arithmetic, filtering and export, independent of Tk widgets."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from sqlite3 import Row

from database import TimeTrackerDB

DAY = timedelta(days=1)


def clock(seconds: int) -> str:
    hours, seconds = divmod(max(seconds, 0), 3600)
    minutes, seconds = divmod(seconds, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}"


def brief(seconds: int) -> str:
    if 0 < seconds < 60:
        return f"{seconds}s"
    hours, minutes = divmod(seconds // 60, 60)
    return f"{hours}h {minutes:02}m"


def parse_stamp(text: str) -> datetime:
    for pattern in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text.strip(), pattern)
        except ValueError:
            pass
    raise ValueError("Enter a date and time like 2026-03-16 09:30.")


def month_bounds(day: date) -> tuple[date, date]:
    first = day.replace(day=1)
    following = (first + 31 * DAY).replace(day=1)
    return first, following - DAY


@dataclass(frozen=True)
class DateRange:
    start: date | None = None
    end: date | None = None

    @classmethod
    def parse(cls, start: str, end: str) -> DateRange:
        try:
            first, last = (
                datetime.strptime(value.strip(), "%Y-%m-%d").date() if value.strip() else None
                for value in (start, end)
            )
        except ValueError:
            raise ValueError("Enter dates as YYYY-MM-DD or leave them blank.") from None
        if first and last and first > last:
            raise ValueError("The start date must be on or before the end date.")
        return cls(first, last)

    def label(self) -> str:
        if self.start and self.end:
            if self.start == self.end:
                return self.start.strftime("%d %b %Y")
            pattern = "%d %b" if self.start.year == self.end.year else "%d %b %y"
            return f"{self.start:{pattern}} – {self.end:%d %b %y}"
        if self.start:
            return f"From {self.start:%d %b %Y}"
        if self.end:
            return f"Until {self.end:%d %b %Y}"
        return "All dates"


@dataclass(frozen=True)
class Totals:
    days: tuple[int, ...]
    month: int

    @classmethod
    def load(cls, db: TimeTrackerDB, today: date) -> Totals:
        monday = datetime.combine(today - today.weekday() * DAY, time.min)
        start, end = month_bounds(today)
        return cls(
            tuple(db.total_seconds_between(monday + i * DAY, monday + (i + 1) * DAY)
                  for i in range(7)),
            db.total_seconds_between(datetime.combine(start, time.min),
                                     datetime.combine(end + DAY, time.min)),
        )

    def with_timer(self, start: datetime | None, now: datetime) -> Totals:
        if start is None or start >= now:
            return self
        midnight = datetime.combine(now.date(), time.min)
        monday = midnight - now.weekday() * DAY

        def overlap(a: datetime, b: datetime) -> int:
            return max(0, int((min(b, now) - max(a, start)).total_seconds()))

        days = tuple(value + overlap(monday + i * DAY, monday + (i + 1) * DAY)
                     for i, value in enumerate(self.days))
        return Totals(days, self.month + overlap(midnight.replace(day=1), now))


def select(rows: list[Row], query: str, column: str, descending: bool) -> list[Row]:
    needle = query.strip().casefold()
    if needle:
        rows = [r for r in rows if needle in r["description"].casefold()
                or needle in r["project_name"].casefold()]

    def key(row: Row) -> str | int:
        value = row[column]
        return value.casefold() if isinstance(value, str) else value

    return sorted(rows, key=key, reverse=descending)


def _for_sheet(value: str) -> str:
    # Preserve the source text in SQLite. Protect spreadsheet users on export.
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


def export(path: Path, rows: list[Row]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["id", "project", "description", "start_time", "end_time", "duration_seconds"])
        for row in rows:
            writer.writerow([row["id"], _for_sheet(row["project_name"]), _for_sheet(row["description"]),
                             row["start_time"], row["end_time"], row["duration_seconds"]])
