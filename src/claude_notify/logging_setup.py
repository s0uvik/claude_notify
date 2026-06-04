"""Logging configuration.

A single rotating file handler writes to ``~/.claude-notify/claude-notify.log``.
Hook handlers run as short-lived subprocesses spawned by Claude Code, so they
must never crash the parent — logging is the primary diagnostic channel.
"""

from __future__ import annotations

import logging
from logging import Handler
from logging.handlers import RotatingFileHandler

from .paths import log_path

_LOGGER_NAME = "claude_notify"
_configured = False


def get_logger(level: str = "INFO") -> logging.Logger:
    """Return the package logger, configuring the file handler once."""
    global _configured
    logger = logging.getLogger(_LOGGER_NAME)

    if not _configured:
        logger.setLevel(logging.DEBUG)  # handler filters; logger stays permissive
        try:
            log_path().parent.mkdir(parents=True, exist_ok=True)
            handler: Handler = RotatingFileHandler(
                log_path(),
                maxBytes=512_000,
                backupCount=3,
                encoding="utf-8",
            )
            handler.setFormatter(
                logging.Formatter(
                    "%(asctime)s %(levelname)-7s %(name)s: %(message)s",
                    datefmt="%Y-%m-%d %H:%M:%S",
                )
            )
            logger.addHandler(handler)
        except OSError:
            # If the log file cannot be opened, fall back to a null handler so
            # callers never blow up over diagnostics.
            logger.addHandler(logging.NullHandler())
        _configured = True

    logger.setLevel(_level_value(level))
    for handler in logger.handlers:
        handler.setLevel(_level_value(level))
    return logger


def _level_value(level: str) -> int:
    return getattr(logging, level.upper(), logging.INFO)
