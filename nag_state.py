"""Persists just enough nag-timing bookkeeping to survive a restart
without double-nagging or losing catch-up. Completion itself is
tracked in the CSV (see storage.py), not here.
"""
import json
import os
import tempfile
from datetime import datetime
from typing import Optional

# Keep state beside the source by default for local development, but use an
# explicit persistent data path in production (configured through .env).
STATE_PATH = os.environ.get("MIGRAINE_STATE_PATH") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "nag_state.json"
)


def load() -> dict:
    if not os.path.exists(STATE_PATH):
        return {"last_nag_sent_at": None, "last_nag_target_date": None}
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return {"last_nag_sent_at": None, "last_nag_target_date": None}
    return {
        "last_nag_sent_at": data.get("last_nag_sent_at"),
        "last_nag_target_date": data.get("last_nag_target_date"),
    }


def save(last_nag_sent_at: datetime, last_nag_target_date: str) -> None:
    data = {
        "last_nag_sent_at": last_nag_sent_at.isoformat(),
        "last_nag_target_date": last_nag_target_date,
    }
    fd, tmp_path = tempfile.mkstemp(
        dir=os.path.dirname(STATE_PATH), prefix=".nag_state_", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp_path, STATE_PATH)
    except BaseException:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise


def last_nag_sent_at() -> Optional[datetime]:
    raw = load().get("last_nag_sent_at")
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        return None


def last_nag_target_date() -> Optional[str]:
    return load().get("last_nag_target_date")
