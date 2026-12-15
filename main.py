"""Launch Half Past from source or a PyInstaller build."""
import argparse
import os
import sqlite3
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import messagebox

from app import TimeTrackerApp


def default_database() -> Path:
    relative = Path("data") / "time_tracker.db"
    if not getattr(sys, "frozen", False):
        return Path(__file__).resolve().parent / relative

    # Previous folder builds put data under _internal. A one-file build's
    # __file__ points into temporary extraction space, which is not persistent.
    folder = Path(sys.executable).resolve().parent
    for location in (folder / relative, folder / "_internal" / relative):
        if location.is_file():
            return location
    local = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share"))
    return local / "Half Past" / "time_tracker.db"


def main() -> None:
    parser = argparse.ArgumentParser(description="Half Past desktop time log")
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--database", type=Path, help="Open or create this SQLite file")
    options.add_argument("--check", action="store_true", help="Test startup with a temporary database")
    args = parser.parse_args()
    if args.check:
        # CI exercises the bundled Tcl/Tk runtime without opening a user's log.
        with TemporaryDirectory() as tmp:
            app = TimeTrackerApp(Path(tmp) / "smoke.db")
            app.withdraw()
            app.update_idletasks()
            app.on_close()
        return
    db_path = args.database or default_database()
    try:
        app = TimeTrackerApp(db_path)
    except (OSError, sqlite3.Error, ValueError) as exc:
        messagebox.showerror("Could not open Half Past", f"{db_path}\n\n{exc}")
        return
    app.mainloop()


if __name__ == "__main__":
    main()
