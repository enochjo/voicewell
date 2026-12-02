"""Where a Bench program's App log goes, set up by each of the Bench's commands as it starts and nowhere below, as a
startup does for a deployed program (the Bench may not import the startups, ADR 21)."""

import logging


def log_to_output(level: int = logging.WARNING) -> None:
    """Sends the program's App log entries of `level` and above to its output, with the rest it prints. A command on
    the Mac shows warnings only, so a replayed session's entry for every Shared trip doesn't bury them; a command on a
    rented GPU passes INFO, so its output keeps the cores hearing is offered and where each trip's time went."""
    logging.basicConfig()
    logging.getLogger("voicewell").setLevel(level)
