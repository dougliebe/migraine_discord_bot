"""CSV-backed storage for daily migraine log entries.

One row per date. Re-submitting for a date fully overwrites that row -
the CSV always reflects the most recent submission for each date.
The CSV itself is the source of truth for whether a given date has been
logged; no separate "completion" state is kept anywhere else.
"""
import csv
import os
import tempfile
from datetime import datetime
from typing import Optional

FIELDNAMES = [
    "date",
    "migraine",
    "maxalt",
    "severity",
    "hydration",
    "sweat_hard",
    "sleep",
    "submitted_at",
]

# Keep the Desktop default for local development, but use an explicit
# persistent data path in production (configured through .env).
CSV_PATH = os.environ.get("MIGRAINE_CSV_PATH") or os.path.join(
    os.path.expanduser("~"), "Desktop", "migraine_log.csv"
)


def _read_rows() -> dict:
    """Returns {date_str: row_dict}. Empty dict if the file doesn't exist yet."""
    if not os.path.exists(CSV_PATH):
        return {}
    rows = {}
    with open(CSV_PATH, "r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            date = row.get("date", "").strip()
            if date:
                rows[date] = row
    return rows


def _write_rows(rows: dict) -> None:
    """Atomically rewrites the CSV, sorted by date."""
    os.makedirs(os.path.dirname(CSV_PATH), exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(
        dir=os.path.dirname(CSV_PATH), prefix=".migraine_log_", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
            writer.writeheader()
            for date in sorted(rows):
                writer.writerow(rows[date])
        os.replace(tmp_path, CSV_PATH)
    except BaseException:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise


def has_entry(date_str: str) -> bool:
    return date_str in _read_rows()


def get_entry(date_str: str) -> Optional[dict]:
    """Returns the row dict for date_str, or None if nothing is logged for it."""
    return _read_rows().get(date_str)


def upsert_row(
    date_str: str,
    migraine: str,
    maxalt: str,
    severity=None,
    hydration=None,
    sweat_hard=None,
    sleep=None,
) -> None:
    rows = _read_rows()
    rows[date_str] = {
        "date": date_str,
        "migraine": migraine,
        "maxalt": maxalt,
        "severity": "" if severity is None else str(severity),
        "hydration": "" if hydration is None else str(hydration),
        "sweat_hard": "" if sweat_hard is None else str(sweat_hard),
        "sleep": "" if sleep is None else str(sleep),
        "submitted_at": datetime.now().isoformat(timespec="seconds"),
    }
    _write_rows(rows)
