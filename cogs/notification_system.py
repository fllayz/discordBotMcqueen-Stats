import discord
from discord.ext import commands


class NotificationSystem(commands.Cog):
    """Скелет системы оповещений (Twitch, YouTube и т.д.)."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot


async def setup(bot: commands.Bot):
    await bot.add_cog(NotificationSystem(bot))

