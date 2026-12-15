from __future__ import annotations

import sqlite3
from datetime import date, datetime
from pathlib import Path

DATETIME_FMT = "%Y-%m-%d %H:%M:%S"


class TimeTrackerDB:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self._init_schema()
        self._ensure_default_project()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE RESTRICT,
                description TEXT NOT NULL DEFAULT '',
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                duration_seconds INTEGER NOT NULL CHECK (duration_seconds >= 0),
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_entries_start_time ON entries(start_time);
            CREATE INDEX IF NOT EXISTS idx_entries_end_time ON entries(end_time);
            CREATE INDEX IF NOT EXISTS idx_entries_project_id ON entries(project_id);

            CREATE TABLE IF NOT EXISTS active_session (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                description TEXT NOT NULL DEFAULT '',
                start_time TEXT NOT NULL
            );
            """
        )
        self.conn.commit()

    def _ensure_default_project(self) -> None:
        with self.conn:
            self.conn.execute(
                """INSERT INTO projects(name, created_at)
                   SELECT 'General', ? WHERE NOT EXISTS (SELECT 1 FROM projects)""",
                (datetime.now().strftime(DATETIME_FMT),),
            )

    def close(self) -> None:
        self.conn.close()

    def list_projects(self) -> list[sqlite3.Row]:
        rows = self.conn.execute(
            "SELECT id, name FROM projects ORDER BY lower(name) ASC"
        ).fetchall()
        return list(rows)

    def add_project(self, name: str) -> int:
        clean = name.strip()
        if not clean:
            raise ValueError("Project name cannot be empty.")
        now = datetime.now().strftime(DATETIME_FMT)
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO projects(name, created_at) VALUES(?, ?)",
                (clean, now),
            )
            return cur.lastrowid

    def rename_project(self, project_id: int, name: str) -> None:
        clean = name.strip()
        if not clean:
            raise ValueError("Project name cannot be empty.")
        with self.conn:
            cur = self.conn.execute("UPDATE projects SET name=? WHERE id=?", (clean, project_id))
            if not cur.rowcount:
                raise ValueError("Project not found.")

    def delete_project(self, project_id: int) -> None:
        # Older schemas cascade project deletes to active_session. Guard the
        # checks and delete with the same write lock, even with two windows.
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            if self.conn.execute("SELECT 1 FROM active_session WHERE project_id=?", (project_id,)).fetchone():
                raise ValueError("Stop the timer before deleting this project.")
            if self.conn.execute("SELECT 1 FROM entries WHERE project_id=?", (project_id,)).fetchone():
                raise ValueError("Move this project's time entries before deleting it.")
            if self.conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0] == 1:
                raise ValueError("Keep at least one project in your time log.")
            if not self.conn.execute("DELETE FROM projects WHERE id=?", (project_id,)).rowcount:
                raise ValueError("Project not found.")

    @staticmethod
    def _values(project_id: int, description: str, start_dt: datetime, end_dt: datetime) -> tuple:
        start = start_dt.replace(microsecond=0)
        end = end_dt.replace(microsecond=0)
        seconds = int((end - start).total_seconds())
        if seconds <= 0:
            raise ValueError("End time must be later than start time.")
        return project_id, description.strip(), start.isoformat(" "), end.isoformat(" "), seconds

    def create_entry(
        self,
        project_id: int,
        description: str,
        start_dt: datetime,
        end_dt: datetime,
    ) -> int:
        with self.conn:
            return self._insert_entry(project_id, description, start_dt, end_dt)

    def _insert_entry(self, project_id, description, start_dt, end_dt) -> int:
        values = self._values(project_id, description, start_dt, end_dt)
        cur = self.conn.execute(
            """
            INSERT INTO entries(project_id, description, start_time, end_time, duration_seconds, created_at)
            VALUES(?, ?, ?, ?, ?, ?)
            """,
            (*values, datetime.now().strftime(DATETIME_FMT)),
        )
        return cur.lastrowid

    def list_entries(
        self,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> list[sqlite3.Row]:
        query = """
            SELECT
                e.id,
                e.project_id,
                p.name AS project_name,
                e.description,
                e.start_time,
                e.end_time,
                e.duration_seconds
            FROM entries e
            JOIN projects p ON p.id = e.project_id
        """
        params: list[str] = []
        conditions = []

        if from_date is not None:
            conditions.append("e.start_time >= ?")
            params.append(from_date.isoformat())
        if to_date is not None:
            conditions.append("e.start_time <= ?")
            params.append(to_date.isoformat() + " 23:59:59")

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        query += " ORDER BY e.start_time DESC, e.id DESC"

        rows = self.conn.execute(query, params).fetchall()
        return list(rows)

    def delete_entry(self, entry_id: int) -> None:
        with self.conn:
            if not self.conn.execute("DELETE FROM entries WHERE id = ?", (entry_id,)).rowcount:
                raise ValueError("Entry not found.")

    def update_entry(
        self,
        entry_id: int,
        project_id: int,
        description: str,
        start_dt: datetime,
        end_dt: datetime,
    ) -> None:
        values = self._values(project_id, description, start_dt, end_dt)
        with self.conn:
            cur = self.conn.execute(
                """UPDATE entries SET project_id=?, description=?, start_time=?,
                   end_time=?, duration_seconds=? WHERE id=?""",
                (*values, entry_id),
            )
            if not cur.rowcount:
                raise ValueError("Entry not found.")

    def set_active_session(
        self,
        project_id: int,
        description: str,
        start_dt: datetime,
    ) -> None:
        with self.conn:
            cur = self.conn.execute(
                """INSERT INTO active_session(id, project_id, description, start_time)
                   VALUES(1, ?, ?, ?) ON CONFLICT(id) DO NOTHING""",
                (project_id, description.strip(), start_dt.strftime(DATETIME_FMT)),
            )
            if not cur.rowcount:
                raise ValueError("A timer is already running. Check the current session.")

    def finish_session(self, session: sqlite3.Row, end_dt: datetime) -> int:
        """Claim just the session shown in this window. Roll back both writes on error."""
        with self.conn:
            cur = self.conn.execute(
                """DELETE FROM active_session
                   WHERE id=1 AND project_id=? AND start_time=? AND description=?""",
                (session["project_id"], session["start_time"], session["description"]),
            )
            if not cur.rowcount:
                raise ValueError("Another window changed the timer. Check the time log.")
            return self._insert_entry(
                session["project_id"], session["description"],
                datetime.fromisoformat(session["start_time"]), end_dt,
            )

    def get_active_session(self) -> sqlite3.Row | None:
        row = self.conn.execute(
            """
            SELECT
                s.project_id,
                p.name AS project_name,
                s.description,
                s.start_time
            FROM active_session s
            JOIN projects p ON p.id = s.project_id
            WHERE s.id = 1
            """
        ).fetchone()
        return row

    def total_seconds_between(self, start_dt: datetime, end_dt: datetime) -> int:
        """Count only time inside [start, end), even across midnight or New Year."""
        if start_dt >= end_dt:
            return 0
        row = self.conn.execute(
            """SELECT COALESCE(SUM(
                   strftime('%s', MIN(end_time, :end)) - strftime('%s', MAX(start_time, :start))
               ), 0)
               FROM entries WHERE start_time < :end AND end_time > :start""",
            {"start": start_dt.strftime(DATETIME_FMT), "end": end_dt.strftime(DATETIME_FMT)},
        ).fetchone()
        return int(row[0])
