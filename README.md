# Migraine Discord Bot

A local Discord bot that nags you in a channel every 30 minutes, starting
at 9am each day, until you log yesterday's migraine data via `/migraine`.
Entries are saved to a CSV on your Desktop.

## How it works

- Every `NAG_CHECK_INTERVAL_MINUTES` (default 5) the bot checks whether
  there's a row in the CSV for **yesterday's date**. If not, and it's past
  `NAG_START_HOUR` (default 9am), it posts a reminder in the configured
  channel — but only once per `NAG_INTERVAL_MINUTES` (default 30), so it
  won't spam faster than that even though it checks more often.
- Run `/migraine` in that channel to log a day. `migraine` (yes/no) and
  `maxalt` (yes/no) are required; `severity` (1-5), `hydration` (0-2),
  `sweat_hard` (yes/no), and `sleep` (0-2) are optional and can be left
  blank. `date` defaults to yesterday but can be set to any past date to
  backfill a missed day.
- Re-running `/migraine` for a date you've already logged is **rejected**
  by default (you'll get an ephemeral error) unless you also pass
  `overwrite:True`. When you do, the whole row is replaced with whatever
  you submit this time — it's not a merge, so re-specify every field you
  want kept, not just the one you're correcting.
- Nagging automatically stops for the day the moment a matching CSV row
  exists — there's no separate "done" flag to get out of sync.
- Run `/find_migraine date:YYYY-MM-DD` to look up what's logged for a
  given date (or a "no entry found" message if nothing's logged yet).
- By default, the CSV lives at `~/Desktop/migraine_log.csv` with columns:
  `date, migraine, maxalt, severity, hydration, sweat_hard, sleep, submitted_at`.
  Set `MIGRAINE_CSV_PATH` and `MIGRAINE_STATE_PATH` in `.env` to place
  persistent data in a VPS data directory.

## Setup

You already have `DISCORD_TOKEN`, `DISCORD_APPLICATION_ID`,
`DISCORD_PUBLIC_KEY`, `DISCORD_GUILD_ID`, and `DISCORD_CHANNEL_ID` in
`.env`. What's still needed:

1. **Invite the bot to your server** (skip if already done): Developer
   Portal → your app → **OAuth2 → URL Generator** → scopes `bot` and
   `applications.commands` → bot permissions `Send Messages`,
   `View Channel`, `Read Message History` → open the generated URL and
   add the bot to your server.
2. Make sure the bot can view/send in the channel matching
   `DISCORD_CHANNEL_ID` (e.g. a `#migraine-log` channel).
3. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

4. Run it:

   ```bash
   python bot.py
   ```

   You should see `Logged in as <bot name>` in the console, and
   `/migraine` should appear in the channel's command list within a
   few seconds.

No privileged Gateway intents (Message Content, Server Members, Presence)
are required — the bot only sends messages and handles slash-command
interactions.

## Testing without waiting a real day

Temporarily set in `.env`:

```
NAG_START_HOUR=0
NAG_CHECK_INTERVAL_MINUTES=1
NAG_INTERVAL_MINUTES=1
```

Make sure there's no CSV row for yesterday's date (delete
`migraine_log.csv` or edit it), restart the bot, and a reminder should
post within about a minute. Run `/migraine` and confirm the reminders
stop, the CSV has the right row, and re-running `/migraine` for the same
date updates the row instead of duplicating it. Restore the normal
values (`9`, `5`, `30`) afterward.

## Keeping it running

This script needs to stay running to nag you — it does **not** run
itself on a schedule. Leave the terminal open, or (optional, not set up
by default) configure it to start automatically via Windows Task
Scheduler / run as a background service.

## Future ideas

- Cloud backup: swapping the CSV writer in `storage.py` for a Google
  Sheets API call is a contained change — the rest of the bot doesn't
  need to change.
