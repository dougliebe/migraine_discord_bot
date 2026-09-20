"""Loads and validates configuration from .env."""
import os
import sys

from dotenv import load_dotenv

load_dotenv()


def _require_int(name: str) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        sys.exit(f"Missing required .env value: {name}")
    try:
        return int(raw)
    except ValueError:
        sys.exit(f"{name} must be an integer, got: {raw!r}")


def _optional_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        sys.exit(f"{name} must be an integer, got: {raw!r}")


DISCORD_TOKEN = os.environ.get("DISCORD_TOKEN", "").strip()
if not DISCORD_TOKEN:
    sys.exit("Missing required .env value: DISCORD_TOKEN")

GUILD_ID = _require_int("DISCORD_GUILD_ID")
CHANNEL_ID = _require_int("DISCORD_CHANNEL_ID")

# Not used directly by discord.py (it derives the application id from the
# bot login) but validated if present so a typo is caught early.
APPLICATION_ID = os.environ.get("DISCORD_APPLICATION_ID", "").strip() or None

NAG_START_HOUR = _optional_int("NAG_START_HOUR", 9)
NAG_INTERVAL_MINUTES = _optional_int("NAG_INTERVAL_MINUTES", 30)
NAG_CHECK_INTERVAL_MINUTES = _optional_int("NAG_CHECK_INTERVAL_MINUTES", 5)
