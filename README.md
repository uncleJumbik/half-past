# Half Past

A desktop time log for people who switch between projects. Pick a project, type a task, and start the timer. The hands show local time. The large digits count how long you've been working.

![Half Past running on Windows with an example week of design work](docs/half-past.png)

## Run

Half Past uses Python 3.10+ with Tk and SQLite. All runtime code uses the Python standard library. If your Linux distribution packages Tk separately, install its `python3-tk` package first.

```sh
git clone https://github.com/uncleJumbik/half-past.git
cd half-past
python main.py
```

On Windows you can also download the **HalfPast-Windows** artifact from a successful [GitHub Actions run](https://github.com/uncleJumbik/half-past/actions/workflows/ci.yml), extract it, and open `HalfPast.exe`. The builds are unsigned.

## Keep a time log

- **Start a session.** Choose **Projects** to add or rename a project. Pick one in the timer, enter an optional description, and press **Start timer**. **Stop & save** writes the entry and clears the running timer in one database transaction.
- **Leave work running.** Close the window and choose **No** when asked to stop. Half Past stores the start time, so you can reopen the application later. Time spent asleep or powered off counts too.
- **Fill a gap.** Choose **Add entry**. Start and end accept `YYYY-MM-DD HH:MM` or `YYYY-MM-DD HH:MM:SS`. Double-click a row to edit it. Use its **…** menu to repeat a task or delete the entry.
- **Review a week.** Hover over a bar for its total. Click to filter to that date, then click again to show all dates. Use **All dates** for presets or a custom range.
- **Export a report.** Search across tasks and projects, then click a column heading to sort. **Export CSV** writes every matching completed entry in that order. The file uses UTF-8 with a BOM. Text beginning with a spreadsheet formula marker gets a leading apostrophe in the export.

![Compact layout showing filtered entries](docs/filtered.png)

The chart counts time inside each day, including the running timer. Weeks start on Monday. The log groups completed sessions by their **start date**. For example, a session from 23:30 to 00:15 adds 30 minutes to Monday and 15 to Tuesday, with one 45-minute entry on Monday. Overlapping manual entries each count toward totals.

Half Past follows local wall-clock time, preserving the original SQLite timestamp format. Clock changes and daylight-saving transitions can affect elapsed time. If the clock moves behind a running session’s start, correct the system clock or wait until it passes the start before stopping. The pending session stays in the database.

## Keyboard

| Shortcut | Action |
| --- | --- |
| Ctrl + Enter | Start or stop the timer in the main window |
| Ctrl + N or Ctrl + S | Open the manual entry editor |
| Ctrl + S in an editor | Save the entry or apply dates |
| Ctrl + F | Focus search |
| Ctrl + P | Manage projects |
| Ctrl + E | Export the filtered log |
| ↑ / ↓, Home / End, PgUp / PgDn | Move through the log |
| Enter / Delete | Edit or request deletion of the selected entry |
| Shift + F10 | Open the selected entry's menu |
| Esc | Clear focused search or dismiss an editor |

## Storage and upgrades

Half Past works offline. Your history and current timer share one local SQLite file. Close the app and back up that file before moving or replacing an installation.

| How you run it | Default database |
| --- | --- |
| From source | `data/time_tracker.db` beside `main.py` |
| Windows executable | `%LOCALAPPDATA%\Half Past\time_tracker.db` |

For compatibility the executable first checks for an existing `data\time_tracker.db` or `_internal\data\time_tracker.db` relative to the executable. A new one-file build stores data outside PyInstaller’s temporary extraction folder.

If the previous Desktop Time Tracker installation is in a separate folder, copy the backed-up database to the corresponding location above before first launch, or pass its path explicitly on each launch. A missing path creates a new log.

```powershell
.\HalfPast.exe --database "D:\Timesheets\time_tracker.db"
python main.py --database "D:\Timesheets\time_tracker.db"
```

## Build on Windows

Run these commands from PowerShell in the repository. The build script creates an isolated `.venv`, installs the pinned PyInstaller dependency and checks startup against a temporary database. Use `-Python` to supply a dedicated build environment instead.

```powershell
.\build_exe.ps1             # dist\HalfPast\HalfPast.exe and its dependencies
.\build_exe.ps1 -OneFile    # dist\HalfPast.exe
```

Keep personal data outside `dist`. Rebuilding replaces the bundle.

## Test

```sh
python -m unittest discover -s tests -v
```

Set `HALF_PAST_TEST_UI=1` to include the Tk integration tests. They use temporary databases and open real windows. The [workflow](.github/workflows/ci.yml) runs the suite on Windows and Ubuntu, then builds and checks the standalone Windows app.

```powershell
$env:HALF_PAST_TEST_UI = '1'
python -m unittest discover -s tests -v
```

```sh
HALF_PAST_TEST_UI=1 xvfb-run -a python -m unittest discover -s tests -v
```

[MIT license](LICENSE)
