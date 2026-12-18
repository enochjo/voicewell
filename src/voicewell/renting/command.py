"""scripts/sessions' subcommands, the owner's way to see the sessions starting or live, end any one, and set the Session
cap, each given its words, Renting and the Accounts, and returning what it prints."""

import argparse
import sys
from collections.abc import Sequence

from voicewell.accounts import Accounts
from voicewell.credits import worded_day
from voicewell.renting import Renting


async def sessions_command(arguments: Sequence[str], renting: Renting, accounts: Accounts) -> str:
    """What scripts/sessions prints, given its words after the command's name. Stops, saying why, when no session of
    the number given is starting or live."""
    parser = argparse.ArgumentParser(
        prog="scripts/sessions", description="The sessions starting or live, and the Session cap."
    )
    subcommands = parser.add_subparsers(dest="subcommand", required=True)
    subcommands.add_parser("list", help="the Session cap, and every session starting or live, by number")
    end = subcommands.add_parser("end", help="end a session, which charges its Host and makes its Receipt as usual")
    end.add_argument("session", type=int, help="the session's number, as list shows it")
    cap = subcommands.add_parser("cap", help="set the most sessions that may be starting or live at once")
    cap.add_argument("cap", type=_cap, help="a whole number; 0 lets no session start")
    words = parser.parse_args(arguments)
    match words.subcommand:
        case "list":
            emails = {account.id: account.email for account in accounts.every_account()}
            return f"The Session cap is {renting.session_cap()}.\n" + "".join(
                f"Session {session.id}: {accounts.group_name(session.group)}, hosted by {emails[session.host]}, "
                f"started {worded_day(session.started)} {session.started:%H:%M} UTC.\n"
                for session in await renting.live_sessions()
            )
        case "end":
            match await renting.end_session(words.session):
                case "not_live":
                    sys.exit(f"No session {words.session} is live. scripts/sessions list lists every live session.")
                case "asked":
                    return f"Asked session {words.session} to end. Its Receipt is made within a minute.\n"
                case "gpu_ended":
                    return (
                        f"Session {words.session} didn't answer, so its GPU was ended. Its Receipt is made within a "
                        "minute.\n"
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
