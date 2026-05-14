from __future__ import annotations

import sys
from pathlib import Path

from loguru import logger


def setup_logger(log_dir: str | Path = "logs", level: str = "INFO"):
    """Configure console and file logging for scraper runs."""
    logger.remove()

    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    logger.add(
        sys.stdout,
        level=level,
        enqueue=True,
        colorize=True,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | {message}",
    )

    logger.add(
        log_path / "scraper.log",
        level=level,
        enqueue=True,
        rotation="10 MB",
        retention="14 days",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} | {message}",
    )

    return logger
