"""scripts/sessions' subcommands, the owner's way to see the sessions starting or live, end any one, read why one never
got ready, and set the Session cap, each given its words and Renting, and returning what it prints."""

import argparse
import sys
from collections.abc import Sequence

from voicewell.front_desk.credits import worded_day
from voicewell.front_desk.renting import Renting


async def sessions_command(arguments: Sequence[str], renting: Renting) -> str:
    """What scripts/sessions prints, given its words after the command's name. Stops, saying why, when no session of
    the number given is starting or live, or has a log kept."""
    parser = argparse.ArgumentParser(
        prog="scripts/sessions", description="The sessions starting or live, and the Session cap."
    )
    subcommands = parser.add_subparsers(dest="subcommand", required=True)
    subcommands.add_parser("list", help="the Session cap, and every session starting or live, by number")
    end = subcommands.add_parser("end", help="end a session, which charges its Host and makes its Receipt as usual")
    end.add_argument("session", type=int, help="the session's number, as list shows it")
    log = subcommands.add_parser("log", help="what the GPU of a session that never got ready logged")
    log.add_argument("session", type=int, nargs="?", help="the session's number; the newest such session's if left out")
    cap = subcommands.add_parser("cap", help="set the most sessions that may be starting or live at once")
    cap.add_argument("cap", type=_cap, help="a whole number; 0 lets no session start")
    words = parser.parse_args(arguments)
    match words.subcommand:
        case "list":
            return f"The Session cap is {renting.session_cap()}.\n" + "".join(
                f"Session {session.number}: {session.group}, hosted by {session.host}, started "
                f"{worded_day(session.started_at)} {session.started_at:%H:%M} UTC.\n"
                for session in renting.live()
            )
        case "end":
            if not await renting.end_session(words.session):
                sys.exit(f"No session {words.session} is live. scripts/sessions list lists every live session.")
            return f"Asked session {words.session} to end. Its Receipt is made as it ends.\n"
        case "log":
            start = renting.failed_start(words.session)
            if start is None:
                sys.exit("No such log is kept. Only a session that never got ready keeps its GPU's log.")
            return (
                f"Session {start.number}: {start.group}, on an {start.card}, started "
                f"{worded_day(start.started_at)} {start.started_at:%H:%M} UTC.\n{start.logged}"
            )
        case "cap":
            renting.set_session_cap(words.cap)
            return f"The Session cap is now {words.cap}.\n"
        case unknown:
            # argparse has already refused any other.
            raise AssertionError(unknown)


def _cap(cap: str) -> int:
    """`cap`, as the owner typed it, as a number of sessions."""
    if not cap.isdigit():
        raise argparse.ArgumentTypeError(f"{cap} isn't a whole number of sessions")
    return int(cap)
