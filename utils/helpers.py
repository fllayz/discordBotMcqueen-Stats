import logging

from loguru import logger


def get_logger(name: str) -> logging.Logger:
    """Wrapper над loguru для единого стиля логов."""
    logger.add("bot.log", rotation="10 MB", retention="7 days", level="INFO")
    return logger.bind(name=name)

