import discord
from discord.ext import commands


class Dashboard(commands.Cog):
    """Команды для вывода статистики сервера в Discord."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot


async def setup(bot: commands.Bot):
    await bot.add_cog(Dashboard(bot))

