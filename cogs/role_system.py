import discord
from discord.ext import commands


class RoleSystem(commands.Cog):
    """Скелет системы авто-ролей по реакциям / кнопкам."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot


async def setup(bot: commands.Bot):
    await bot.add_cog(RoleSystem(bot))

