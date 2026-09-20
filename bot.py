"""Local Discord bot: nags in a channel every NAG_INTERVAL_MINUTES,
starting at NAG_START_HOUR each day, until the /migraine slash command
has been used to log yesterday's data. Data is written to a CSV on
the Desktop (see storage.py).
"""
from datetime import date, datetime, timedelta
from typing import Optional

import discord
from discord import app_commands
from discord.app_commands import Choice
from discord.ext import commands, tasks

import config
import nag_state
import storage

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)


def yesterday_str() -> str:
    return (date.today() - timedelta(days=1)).isoformat()


def parse_date_arg(date_str: Optional[str]):
    """Parses a YYYY-MM-DD arg, defaulting to yesterday when omitted.

    Returns (target_date, error_message) - exactly one of the two is None.
    """
    if date_str is None:
        return yesterday_str(), None
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").date().isoformat(), None
    except ValueError:
        return None, (
            f"Couldn't parse date '{date_str}'. Use YYYY-MM-DD format, e.g. 2026-08-06."
        )


@bot.event
async def setup_hook():
    guild = discord.Object(id=config.GUILD_ID)
    bot.tree.copy_global_to(guild=guild)
    await bot.tree.sync(guild=guild)
    nag_loop.start()


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} (id: {bot.user.id})")


@tasks.loop(minutes=config.NAG_CHECK_INTERVAL_MINUTES)
async def nag_loop():
    now = datetime.now()
    if now.hour < config.NAG_START_HOUR:
        return

    target_date = yesterday_str()
    if storage.has_entry(target_date):
        return

    last_sent = nag_state.last_nag_sent_at()
    last_target = nag_state.last_nag_target_date()

    due = (
        last_target != target_date
        or last_sent is None
        or (now - last_sent) >= timedelta(minutes=config.NAG_INTERVAL_MINUTES)
    )
    if not due:
        return

    channel = bot.get_channel(config.CHANNEL_ID)
    if channel is None:
        try:
            channel = await bot.fetch_channel(config.CHANNEL_ID)
        except discord.DiscordException as e:
            print(f"Could not reach channel {config.CHANNEL_ID}: {e}")
            return

    await channel.send(
        f"\N{WARNING SIGN} No migraine log for **{target_date}** yet. "
        f"Use `/migraine` to log it."
    )
    nag_state.save(now, target_date)


@nag_loop.before_loop
async def before_nag_loop():
    await bot.wait_until_ready()


YES_NO_CHOICES = [Choice(name="Yes", value="yes"), Choice(name="No", value="no")]


@bot.tree.command(name="migraine", description="Log migraine data for a day")
@app_commands.describe(
    migraine="Did you have a migraine?",
    maxalt="Did you take Maxalt?",
    date="Date to log, YYYY-MM-DD (defaults to yesterday)",
    severity="Severity 1-5",
    hydration="Hydration level 0-2",
    sweat_hard="Sweated hard / intense exercise that day?",
    sleep="Sleep quality 0-2",
    overwrite="Required to replace a date that's already logged",
)
@app_commands.choices(
    migraine=YES_NO_CHOICES, maxalt=YES_NO_CHOICES, sweat_hard=YES_NO_CHOICES
)
async def migraine(
    interaction: discord.Interaction,
    migraine: Choice[str],
    maxalt: Choice[str],
    date: Optional[str] = None,
    severity: Optional[app_commands.Range[int, 1, 5]] = None,
    hydration: Optional[app_commands.Range[int, 0, 2]] = None,
    sweat_hard: Optional[Choice[str]] = None,
    sleep: Optional[app_commands.Range[int, 0, 2]] = None,
    overwrite: Optional[bool] = False,
):
    target_date, err = parse_date_arg(date)
    if err:
        await interaction.response.send_message(err, ephemeral=True)
        return

    if storage.has_entry(target_date) and not overwrite:
        await interaction.response.send_message(
            f"An entry for **{target_date}** already exists. "
            f"Re-run with `overwrite:True` if you want to replace it "
            f"(this replaces the whole row, not just the fields you specify).",
            ephemeral=True,
        )
        return

    storage.upsert_row(
        target_date,
        migraine=migraine.value,
        maxalt=maxalt.value,
        severity=severity,
        hydration=hydration,
        sweat_hard=sweat_hard.value if sweat_hard else None,
        sleep=sleep,
    )

    verb = "Overwrote" if overwrite else "Logged"
    summary = (
        f"{verb} **{target_date}**: migraine={migraine.value}"
        f", maxalt={maxalt.value}"
        f", severity={severity if severity is not None else '-'}"
        f", hydration={hydration if hydration is not None else '-'}"
        f", sweat_hard={sweat_hard.value if sweat_hard else '-'}"
        f", sleep={sleep if sleep is not None else '-'}"
    )
    await interaction.response.send_message(summary, ephemeral=True)


@bot.tree.command(name="find_migraine", description="Look up logged migraine data for a date")
@app_commands.describe(date="Date to look up, YYYY-MM-DD")
async def find_migraine(interaction: discord.Interaction, date: str):
    target_date, err = parse_date_arg(date)
    if err:
        await interaction.response.send_message(err, ephemeral=True)
        return

    row = storage.get_entry(target_date)
    if row is None:
        await interaction.response.send_message(
            f"No entry found for **{target_date}**.", ephemeral=True
        )
        return

    summary = (
        f"**{target_date}**: migraine={row.get('migraine') or '-'}"
        f", maxalt={row.get('maxalt') or '-'}"
        f", severity={row.get('severity') or '-'}"
        f", hydration={row.get('hydration') or '-'}"
        f", sweat_hard={row.get('sweat_hard') or '-'}"
        f", sleep={row.get('sleep') or '-'}"
        f"\n-# submitted {row.get('submitted_at') or '-'}"
    )
    await interaction.response.send_message(summary, ephemeral=True)


if __name__ == "__main__":
    bot.run(config.DISCORD_TOKEN)
