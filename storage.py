"""CSV-backed storage for daily migraine log entries.

One row per date. Re-submitting for a date fully overwrites that row -
the CSV always reflects the most recent submission for each date.
The CSV itself is the source of truth for whether a given date has been
logged; no separate "completion" state is kept anywhere else.
"""
import csv
import os
import tempfile
from datetime import date, datetime, timedelta
from typing import Optional

FIELDNAMES = [
    "date",
    "migraine",
    "maxalt",
    "otc_painkiller",
    "alcohol",
    "hard_exercise",
    "nap",
    "migraine_timing",
    "bad_sleep",
    "dehydrated",
    "submitted_at",
]

REQUIRED_FIELDS = (
    "migraine",
    "maxalt",
    "otc_painkiller",
    "alcohol",
    "hard_exercise",
    "nap",
    "bad_sleep",
    "dehydrated",
)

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
                # Project rows onto the current schema so an older CSV can
                # still be read and rewritten after fields are added.
                writer.writerow({field: rows[date].get(field, "") for field in FIELDNAMES})
        os.replace(tmp_path, CSV_PATH)
    except BaseException:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise


def _is_complete(row: dict) -> bool:
    """Whether a row contains every required answer for the current form."""
    if any(not row.get(field, "").strip() for field in REQUIRED_FIELDS):
        return False
    if row.get("migraine") == "yes":
        return row.get("migraine_timing", "").strip() in {
            "morning",
            "afternoon",
            "night",
        }
    return not row.get("migraine_timing", "").strip()


def has_entry(date_str: str) -> bool:
    row = _read_rows().get(date_str)
    return row is not None and _is_complete(row)


def get_entry(date_str: str) -> Optional[dict]:
    """Returns the row dict for date_str, or None if nothing is logged for it."""
    return _read_rows().get(date_str)


def migraine_stats(as_of_date: str) -> dict:
    """Return migraine counts and streaks through a logged date.

    Rows with a valid yes/no migraine answer are included in the totals,
    including older rows from before the current form was added. The
    seven-day count covers as_of_date and the six preceding calendar days.
    """
    rows = _read_rows()
    data_rows = {
        row_date: row
        for row_date, row in rows.items()
        if row.get("migraine") in {"yes", "no"}
    }
    as_of = date.fromisoformat(as_of_date)

    seven_day_migraines = sum(
        data_rows.get((as_of - timedelta(days=offset)).isoformat(), {}).get("migraine")
        == "yes"
        for offset in range(7)
    )

    streak = 0
    current_date = as_of
    while data_rows.get(current_date.isoformat(), {}).get("migraine") == "yes":
        streak += 1
        current_date -= timedelta(days=1)

    total_days = len(data_rows)
    migraine_days = sum(row.get("migraine") == "yes" for row in data_rows.values())
    migraine_percent = (migraine_days / total_days * 100) if total_days else 0.0

    return {
        "seven_day_migraines": seven_day_migraines,
        "migraine_streak": streak,
        "migraine_percent": migraine_percent,
        "total_days": total_days,
    }


def upsert_row(
    date_str: str,
    migraine: str,
    maxalt: str,
    otc_painkiller: str,
    alcohol: str,
    hard_exercise: str,
    nap: str,
    migraine_timing: Optional[str],
    bad_sleep: str,
    dehydrated: str,
) -> None:
    rows = _read_rows()
    rows[date_str] = {
        "date": date_str,
        "migraine": migraine,
        "maxalt": maxalt,
        "otc_painkiller": otc_painkiller,
        "alcohol": alcohol,
        "hard_exercise": hard_exercise,
        "nap": nap,
        "migraine_timing": "" if migraine_timing is None else migraine_timing,
        "bad_sleep": bad_sleep,
        "dehydrated": dehydrated,
        "submitted_at": datetime.now().isoformat(timespec="seconds"),
    }
    _write_rows(rows)
