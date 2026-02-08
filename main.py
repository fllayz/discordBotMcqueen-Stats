import asyncio
import logging
import os

import discord
from discord.ext import commands
from dotenv import load_dotenv

from config.settings import get_settings


log = logging.getLogger("bot")


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


async def main() -> None:
    load_dotenv()
    setup_logging()

    settings = get_settings()

    intents = discord.Intents.default()
    intents.message_content = True
    intents.members = True
    intents.voice_states = True
    intents.guilds = True
    intents.reactions = True

    bot = commands.Bot(
        command_prefix=settings.command_prefix,
        intents=intents,
    )

    # simple health-check command
    @bot.command(name="ping")
    async def ping(ctx: commands.Context) -> None:
        await ctx.reply("Pong!")

    # load core cogs dynamically when you add them
    initial_cogs = [
        "cogs.voice_system",
        "cogs.ticket_system",
        "cogs.role_system",
        "cogs.notification_system",
        "cogs.admin_panel",
        "cogs.dashboard",
        "cogs.inline_menu",
        "cogs.family_applications",
    ]

    for ext in initial_cogs:
        try:
            await bot.load_extension(ext)
            log.info("Loaded extension %s", ext)
        except Exception:
            log.exception("Failed to load extension %s", ext)

    # синхронизация слэш-команд (в т.ч. /menu и /setup_family_panel)
    @bot.event
    async def on_ready():
        try:
            if settings.dev_guild_id:
                guild = discord.Object(id=settings.dev_guild_id)
                await bot.tree.sync(guild=guild)
                log.info("Synced application commands for guild %s.", settings.dev_guild_id)
            else:
                await bot.tree.sync()
                log.info("Synced global application commands.")
        except Exception:
            log.exception("Failed to sync application commands.")

        log.info("Logged in as %s (%s)", bot.user, bot.user.id if bot.user else "unknown")

    await bot.start(settings.discord_token)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("Bot shutdown requested by user.")
