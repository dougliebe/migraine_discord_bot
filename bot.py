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

    # Register commands for this guild only. Discord lists global and guild
    # commands separately, so registering both shows every command twice.
    # Syncing the emptied global list also removes any registered earlier.
    bot.tree.copy_global_to(guild=guild)
    bot.tree.clear_commands(guild=None)
    synced = await bot.tree.sync(guild=guild)
    await bot.tree.sync()
    print(f"Synced guild commands: {[command.name for command in synced]}")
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


TIMING_CHOICES = [
    Choice(name="Morning", value="morning"),
    Choice(name="Afternoon", value="afternoon"),
    Choice(name="Night", value="night"),
]


@bot.tree.command(name="migraine", description="Log migraine data for a day")
@app_commands.describe(
    migraine="Did you have a migraine?",
    maxalt="Did you take Maxalt?",
    otc_painkiller="Did you take an over-the-counter painkiller?",
    alcohol="Did you drink alcohol?",
    hard_exercise="Did you do hard exercise?",
    nap="Did you take a nap?",
    bad_sleep="Did you sleep badly?",
    dehydrated="Were you dehydrated?",
    migraine_timing="When was the migraine? Required when migraine is Yes.",
    date="Date to log, YYYY-MM-DD (defaults to yesterday)",
    overwrite="Replace a date that's already logged",
)
@app_commands.choices(
    migraine=YES_NO_CHOICES,
    maxalt=YES_NO_CHOICES,
    otc_painkiller=YES_NO_CHOICES,
    alcohol=YES_NO_CHOICES,
    hard_exercise=YES_NO_CHOICES,
    nap=YES_NO_CHOICES,
    bad_sleep=YES_NO_CHOICES,
    dehydrated=YES_NO_CHOICES,
    migraine_timing=TIMING_CHOICES,
)
async def migraine(
    interaction: discord.Interaction,
    migraine: Choice[str],
    maxalt: Choice[str],
    otc_painkiller: Choice[str],
    alcohol: Choice[str],
    hard_exercise: Choice[str],
    nap: Choice[str],
    bad_sleep: Choice[str],
    dehydrated: Choice[str],
    migraine_timing: Optional[Choice[str]] = None,
    date: Optional[str] = None,
    overwrite: Optional[bool] = False,
):
    if migraine.value == "yes" and migraine_timing is None:
        await interaction.response.send_message(
            "Please select a migraine timing when migraine is Yes.", ephemeral=True
        )
        return
    if migraine.value == "no" and migraine_timing is not None:
        await interaction.response.send_message(
            "Leave migraine timing blank when migraine is No.", ephemeral=True
        )
        return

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
        otc_painkiller=otc_painkiller.value,
        alcohol=alcohol.value,
        hard_exercise=hard_exercise.value,
        nap=nap.value,
        migraine_timing=migraine_timing.value if migraine_timing else None,
        bad_sleep=bad_sleep.value,
        dehydrated=dehydrated.value,
    )
    stats = storage.migraine_stats(target_date)

    verb = "Overwrote" if overwrite else "Logged"
    summary = (
        f"{verb} **{target_date}**: migraine={migraine.value}"
        f", maxalt={maxalt.value}"
        f", otc_painkiller={otc_painkiller.value}"
        f", alcohol={alcohol.value}"
        f", hard_exercise={hard_exercise.value}"
        f", nap={nap.value}"
        f", migraine_timing={migraine_timing.value if migraine_timing else '-'}"
        f", bad_sleep={bad_sleep.value}"
        f", dehydrated={dehydrated.value}"
        f"\n\n**Migraine stats through {target_date}**:"
        f"\n- Migraines in the last 7 days: {stats['seven_day_migraines']}"
        f"\n- Migraine day streak: {stats['migraine_streak']}"
        f"\n- Days with a migraine: {stats['migraine_percent']:.1f}%"
        f" of {stats['total_days']} logged days"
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
        f", otc_painkiller={row.get('otc_painkiller') or '-'}"
        f", alcohol={row.get('alcohol') or '-'}"
        f", hard_exercise={row.get('hard_exercise') or '-'}"
        f", nap={row.get('nap') or '-'}"
        f", migraine_timing={row.get('migraine_timing') or '-'}"
        f", bad_sleep={row.get('bad_sleep') or '-'}"
        f", dehydrated={row.get('dehydrated') or '-'}"
        f"\n-# submitted {row.get('submitted_at') or '-'}"
    )
    await interaction.response.send_message(summary, ephemeral=True)


if __name__ == "__main__":
    bot.run(config.DISCORD_TOKEN)
