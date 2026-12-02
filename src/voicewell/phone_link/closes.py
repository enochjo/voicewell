"""Every way a Phone connection closes, as both ends name it (ADRs 111, 120)."""

import enum
from typing import Literal


class Close(enum.Enum):
    """Every way the Session app closes a Phone connection, each named for what the Phone should make of it;
    the Session app closes with no other, but drops every connection when its session is lost (ADR 120). Its value is
    the close's code, as a Phone receives it.
    """

    # Its link doesn't let it into this session.
    NOT_LET_IN = 4003


# How a Phone names any close the Session app doesn't make, such as a network drop or a connection that never opened.
DROPPED: Literal["DROPPED"] = "DROPPED"

# How a Phone connection closed, as a Phone names it: as a close the Session app makes, or DROPPED for any other.
type ClosedAs = Close | Literal["DROPPED"]


def closed_as(code: int) -> ClosedAs:
    """How a Phone connection that closed with `code` closed, as a Phone page names it: the Session app's close with
    that code, or DROPPED for any close the Session app doesn't make."""
    return next((close for close in Close if close.value == code), DROPPED)


# The code of a server's failure, 1011, which is no Close, so a Phone takes it as it takes a network drop: the Session
# app drops every Phone connection with it when its session is lost (ADR 120), and a web server closes a connection with
# it when the app serving that connection fails.
SERVER_FAILED = 1011
