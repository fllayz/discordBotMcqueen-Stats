from functools import wraps
from typing import Callable

from discord.ext import commands


def admin_only():
    """Проверка прав администратора для команд."""

    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(self, ctx: commands.Context, *args, **kwargs):
            if not ctx.author.guild_permissions.administrator:
                await ctx.reply("У вас нет прав для этой команды.", mention_author=False)
                return
            return await func(self, ctx, *args, **kwargs)

        return wrapper

    return decorator

