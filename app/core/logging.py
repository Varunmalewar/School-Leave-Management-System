"""Logging configuration that is safe for API process startup."""

import logging


def configure_logging(level: str) -> None:
    """Configure concise process-wide logs once during application startup."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        force=True,
    )
