"""Logging helpers."""

import logging


def get_logger(level: str = "INFO") -> logging.Logger:
    """Return the project logger with simple console output."""
    logger = logging.getLogger("cv_module")
    logger.setLevel(level.upper())

    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)

    logger.propagate = False
    return logger
