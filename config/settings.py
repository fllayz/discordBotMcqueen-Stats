import os
from functools import lru_cache

from pydantic import BaseModel
from dotenv import load_dotenv


class Settings(BaseModel):
    # Discord / bot
    discord_token: str
    command_prefix: str = "!"

    # Database & cache
    database_url: str = "sqlite+aiosqlite:///./bot.db"
    redis_url: str = "redis://redis:6379/0"

    # Web panel
    web_host: str = "0.0.0.0"
    web_port: int = 8000
    web_secret_key: str = "CHANGE_ME"

    # Misc
    environment: str = "development"
    dev_guild_id: int | None = None


@lru_cache
def get_settings() -> Settings:
    load_dotenv()

    return Settings(
        discord_token=os.getenv("DISCORD_TOKEN", "PLEASE_SET_TOKEN"),
        command_prefix=os.getenv("COMMAND_PREFIX", "!"),
        database_url=os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./bot.db"),
        redis_url=os.getenv("REDIS_URL", "redis://redis:6379/0"),
        web_host=os.getenv("WEB_HOST", "0.0.0.0"),
        web_port=int(os.getenv("WEB_PORT", "8000")),
        web_secret_key=os.getenv("WEB_SECRET_KEY", "CHANGE_ME"),
        environment=os.getenv("ENVIRONMENT", "development"),
        dev_guild_id=int(os.getenv("DEV_GUILD_ID")) if os.getenv("DEV_GUILD_ID") else None,
    )

