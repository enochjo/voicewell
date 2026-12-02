"""What a Phone shows from the lines it is sent, stated once for both halves of the Phone link (ADR 111)."""

from collections.abc import Iterable

from voicewell.phone_link.messages import LineSaved


def lines_shown(received: Iterable[LineSaved]) -> tuple[LineSaved, ...]:
    """The lines a Phone shows, from every line it was sent so far, `received`, in the order they arrived: each line
    replacing any that arrived before it with its id, all in the order said, and lines said at the same moment in the
    order of their ids. The Phone page's pure piece and the Stand-in Phone both show by it; the browser half is
    generated from it."""
    by_id = {line.id: line for line in received}
    return tuple(sorted(by_id.values(), key=lambda line: (line.said_at, line.id)))
