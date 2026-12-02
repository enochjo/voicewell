"""The startups: each puts one deployed program together, and only they build adapters (ADR 51)."""

import logging


def log_to_output(level: int = logging.INFO) -> None:
    """Sends the program's App log entries of `level` and above to its output, with the rest it prints. Each startup
    calls it first, and nothing below a startup sets logging up; the Bench's commands do the same through its own
    `voicewell.bench.app_log`."""
    logging.basicConfig()
    logging.getLogger("voicewell").setLevel(level)
