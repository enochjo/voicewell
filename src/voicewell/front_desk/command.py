"""scripts/desk, on the Front desk's machine: the owner's one command, for the Accounts, Gifts, Receipts, sessions and
Enrolled voices. It puts a second Front desk together on the running one's database, which that one goes on from."""

import argparse
import sys
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal, InvalidOperation

from voicewell.front_desk.accounts import Account
from voicewell.front_desk.credits import Statement, dollars
from voicewell.front_desk.credits.tabs import Receipt
from voicewell.front_desk.database import SessionNumber
from voicewell.front_desk.groups import GroupId
from voicewell.front_desk.main import FrontDesk, assembled, real_outside
from voicewell.shared.desk_link import ForgetVoice


def main() -> None:
    """Prints what scripts/desk does with the words it was given."""
    print(desk_command(sys.argv[1:], assembled(real_outside())), end="")


def desk_command(arguments: Sequence[str], desk: FrontDesk) -> str:
    """What scripts/desk prints, given its words after the command's name. Stops, saying why, when what they name isn't
    there."""
    parser = argparse.ArgumentParser(prog="scripts/desk", description="The owner's way to run the Front desk.")
    subcommands = parser.add_subparsers(dest="subcommand", required=True)
    subcommands.add_parser(
        "accounts", help="every Account, with its Credits, its Gifts and any refund Stripe hasn't confirmed"
    )
    receipts = subcommands.add_parser("receipts", help="every Receipt of the sessions an Account hosted, newest first")
    receipts.add_argument("email", help="the Account's Google email, as accounts shows it")
    for name, purpose in (("gift", "give an Account a Gift"), ("take-back", "take back an Account's unspent Gifts")):
        gift = subcommands.add_parser(name, help=purpose)
        gift.add_argument("email", help="the Account's Google email, as accounts shows it")
        gift.add_argument("amount", type=_cents, help="in dollars, such as 5 or 2.50")
        gift.add_argument("note", nargs="+", help="why, kept with it")
    subcommands.add_parser("sessions", help="every session starting or live, and the most there may be at once")
    end = subcommands.add_parser("end", help="end a session, which charges its Host and makes its Receipt as usual")
    end.add_argument("session", type=_whole_number, help="the session's number, as sessions shows it")
    log = subcommands.add_parser("log", help="what the GPU of a session that isn't ready, or never was, logged")
    log.add_argument("session", type=_whole_number, nargs="?", help="the session's number; the newest such if left out")
    cap = subcommands.add_parser("cap", help="set the most sessions that may be starting or live at once")
    cap.add_argument("cap", type=_whole_number, help="0 lets no session start")
    subcommands.add_parser("voices", help="every Group, with the Voice names it remembers")
    forget = subcommands.add_parser("forget", help="forget a Group's voice for good, at once")
    forget.add_argument("group", type=_whole_number, help="the Group's number, as voices shows it")
    forget.add_argument("name", nargs="+", help="the voice's Voice name, exactly as voices shows it")
    words = parser.parse_args(arguments)
    match words.subcommand:
        case "accounts":
            named = [(f"{account.email} ({account.name})", account.id) for account in desk.accounts.every()]
            deleted = [(f"Deleted Account {account}", account) for account in desk.credits.closed()]
            return "".join(f"{who}: {_money(desk.credits.statement(id_))}" for who, id_ in [*named, *deleted])
        case "receipts":
            money = desk.credits.statement(_with_email(desk, words.email).id)
            return "".join(f"{_receipt(receipt)}\n\n" for receipt in money.receipts)
        case "gift":
            account = _with_email(desk, words.email)
            desk.credits.give_gift(account.id, words.amount, " ".join(words.note))
            return f"Gave {account.email} a Gift of {dollars(words.amount)}. {_credits_now(desk, account)}"
        case "take-back":
            account = _with_email(desk, words.email)
            taken = desk.credits.take_back_gift(account.id, words.amount, " ".join(words.note))
            return f"Took back {dollars(taken)} of {account.email}'s Gifts. {_credits_now(desk, account)}"
        case "sessions":
            emails = {account.id: account.email for account in desk.accounts.every()}
            return f"At most {desk.sessions.cap} sessions may be starting or live at once.\n" + "".join(
                f"Session {session.number}: {session.group_name}, hosted by {emails[session.host]}, started "
                f"{_minute(session.started_at)}.\n"
                for session in desk.sessions.live()
            )
        case "end":
            if not desk.sessions.end_number(SessionNumber(words.session)):
                sys.exit(f"No session {words.session} is starting or live. scripts/desk sessions lists every one.")
            return f"Session {words.session} is ending: its Host pays no more, and its Phones hear so within seconds.\n"
        case "log":
            start = desk.sessions.failed_start(None if words.session is None else SessionNumber(words.session))
            if start is None:
                sys.exit("No such log is kept. Only a session that isn't ready, or never was, keeps its GPU's log.")
            return (
                f"Session {start.number}: {start.group_name}, on an {start.card}, started "
                f"{_minute(start.started_at)}.\n{start.logged}"
            )
        case "cap":
            desk.sessions.cap = words.cap
            return f"At most {words.cap} sessions may now be starting or live at once.\n"
        case "voices":
            return "".join(
                f"Group {group.id}, {group.name}: "
                f"{', '.join(sorted(kept.voice.name for kept in desk.groups.voices(group.id))) or 'no voices'}\n"
                for group in desk.groups.every()
            )
        case "forget":
            return _forgotten(desk, GroupId(words.group), " ".join(words.name))
        case unknown:
            # argparse has already refused any other.
            raise AssertionError(unknown)


def _forgotten(desk: FrontDesk, group: GroupId, name: str) -> str:
    going = [kept.voice.id for kept in desk.groups.voices(group) if kept.voice.name == name]
    if not going:
        sys.exit(f"Group {group} remembers no voice named {name}. scripts/desk voices lists every one.")
    for voice in going:
        desk.groups.change_voice(group, ForgetVoice(voice, version=None))
    return f"Group {group} has forgotten {name}.\n"


def _whole_number(typed: str) -> int:
    if not typed.isdecimal():
        raise argparse.ArgumentTypeError(f"{typed} isn't a whole number")
    return int(typed)


def _cents(amount: str) -> int:
    """`amount`, dollars as the owner typed them, such as 5, $5 or 2.50, in cents."""
    try:
        cents = Decimal(amount.removeprefix("$")) * 100
    except InvalidOperation:
        raise argparse.ArgumentTypeError(f"{amount} isn't an amount of dollars") from None
    if not cents.is_finite() or cents <= 0 or cents != cents.to_integral_value():
        raise argparse.ArgumentTypeError(f"{amount} isn't a whole number of cents above nothing")
    return int(cents)


def _with_email(desk: FrontDesk, email: str) -> Account:
    """The Account whose Google email is `email`, or stops, saying none has."""
    found = next((account for account in desk.accounts.every() if account.email == email), None)
    if found is None:
        sys.exit(f"No Account has the email {email}. scripts/desk accounts lists every Account.")
    return found


def _credits_now(desk: FrontDesk, account: Account) -> str:
    return f"Their Credits are now {desk.credits.statement(account.id).credits}.\n"


def _money(money: Statement) -> str:
    return f"{money.credits} of Credits, {money.unspent_gifts} of them Gifts unspent.\n" + "".join(
        f"  Stripe hasn't confirmed a refund of {waiting.amount} of payment {waiting.payment}, asked "
        f"{_minute(waiting.asked_at)}; it is asked again until it does.\n"
        for waiting in money.refunds_waiting
    )


def _receipt(receipt: Receipt) -> str:
    lines = [
        f"{receipt.group}, {_minute(receipt.started_at)}, {receipt.graphics_card} at {receipt.hourly_price} an hour",
        f"Start-up: {receipt.start_up_minutes} min, {receipt.start_up_cost}",
        f"Session: {receipt.session_minutes} min, {receipt.session_cost}",
        f"{receipt.translator} input: {receipt.input_tokens:,} tokens at {receipt.input_price} per million",
        f"{receipt.translator} output: {receipt.output_tokens:,} tokens at {receipt.output_price} per million",
        f"{receipt.translator} cost: {receipt.translation_cost}",
        f"Total: {receipt.total}",
        f"Credits before: {receipt.credits_before}",
        f"Credits after: {receipt.credits_after}",
    ]
    if receipt.out_of_credits:
        lines.append("Ended because the Host's Credits ran out.")
    return "\n".join(lines)


def _minute(moment: datetime) -> str:
    """`moment` as a person reads it, such as 1 Jan 2026 09:30 UTC."""
    return f"{moment.day} {moment:%b %Y %H:%M} UTC"
