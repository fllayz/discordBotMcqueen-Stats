import discord
from discord.ext import commands


class AdminPanel(commands.Cog):
    """Заглушка для интеграции с веб-панелью и админ-команд."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot


async def setup(bot: commands.Bot):
    await bot.add_cog(AdminPanel(bot))

