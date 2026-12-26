import argparse
import sys
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal, InvalidOperation

import httpx2

from voicewell.front_desk.accounts import Account
from voicewell.front_desk.credits import Statement, dollars
from voicewell.front_desk.credits.tabs import Receipt
from voicewell.front_desk.database import SessionNumber
from voicewell.front_desk.groups import GroupId
from voicewell.front_desk.main import FrontDesk, assembled, real_outside
from voicewell.shared.desk_link import ForgetVoice


def main() -> None:
    print(desk_command(sys.argv[1:], assembled(real_outside(httpx2.AsyncHTTPTransport))), end="")


def desk_command(arguments: Sequence[str], desk: FrontDesk) -> str:
    words = _parser().parse_args(arguments)
    said: str = words.answered_by(desk, words)
    return said


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="scripts/desk", description="The owner's way to run the Front desk.")
    subcommands = parser.add_subparsers(dest="subcommand", required=True)
    subcommands.add_parser(
        "accounts", help="every Account, with its Credits, its Gifts and any refund Stripe hasn't confirmed"
    ).set_defaults(answered_by=_accounts)
    receipts = subcommands.add_parser("receipts", help="every Receipt of the sessions an Account hosted, newest first")
    receipts.set_defaults(answered_by=_receipts)
    receipts.add_argument("email", help="the Account's Google email, as accounts shows it")
    for name, purpose, answered_by in (
        ("gift", "give an Account a Gift", _gift),
        ("take-back", "take back an Account's unspent Gifts", _take_back),
    ):
        gift = subcommands.add_parser(name, help=purpose)
        gift.set_defaults(answered_by=answered_by)
        gift.add_argument("email", help="the Account's Google email, as accounts shows it")
        gift.add_argument("amount", type=_cents, help="in dollars, such as 5 or 2.50")
        gift.add_argument("note", nargs="+", help="why, kept with it")
    subcommands.add_parser(
        "sessions", help="every session starting or live, and the most there may be at once"
    ).set_defaults(answered_by=_sessions)
    end = subcommands.add_parser("end", help="end a session, which charges its Host and makes its Receipt as usual")
    end.set_defaults(answered_by=_end)
    end.add_argument("session", type=_whole_number, help="the session's number, as sessions shows it")
    log = subcommands.add_parser("log", help="what the GPU of a session that isn't ready, or never was, logged")
    log.set_defaults(answered_by=_log)
    log.add_argument("session", type=_whole_number, nargs="?", help="the session's number; the newest such if left out")
    cap = subcommands.add_parser("cap", help="set the most sessions that may be starting or live at once")
    cap.set_defaults(answered_by=_cap)
    cap.add_argument("cap", type=_whole_number, help="0 lets no session start")
    subcommands.add_parser("voices", help="every Group, with the Voice names it remembers").set_defaults(
        answered_by=_voices
    )
    forget = subcommands.add_parser("forget", help="forget a Group's voice for good, at once")
    forget.set_defaults(answered_by=_forget)
    forget.add_argument("group", type=_whole_number, help="the Group's number, as voices shows it")
    forget.add_argument("name", nargs="+", help="the voice's Voice name, exactly as voices shows it")
    return parser


def _accounts(desk: FrontDesk, _words: argparse.Namespace) -> str:
    named = [(f"{account.email} ({account.name})", account.id) for account in desk.accounts.every()]
    deleted = [(f"Deleted Account {account}", account) for account in desk.credits.closed()]
    return "".join(f"{who}: {_money(desk.credits.statement(id_))}" for who, id_ in [*named, *deleted])


def _receipts(desk: FrontDesk, words: argparse.Namespace) -> str:
    money = desk.credits.statement(_with_email(desk, words.email).id)
    return "".join(f"{_receipt(receipt)}\n\n" for receipt in money.receipts)


def _gift(desk: FrontDesk, words: argparse.Namespace) -> str:
    account = _with_email(desk, words.email)
    desk.credits.give_gift(account.id, words.amount, " ".join(words.note))
    return f"Gave {account.email} a Gift of {dollars(words.amount)}. {_credits_now(desk, account)}"


def _take_back(desk: FrontDesk, words: argparse.Namespace) -> str:
    account = _with_email(desk, words.email)
    taken = desk.credits.take_back_gift(account.id, words.amount, " ".join(words.note))
    return f"Took back {dollars(taken)} of {account.email}'s Gifts. {_credits_now(desk, account)}"


def _sessions(desk: FrontDesk, _words: argparse.Namespace) -> str:
    emails = {account.id: account.email for account in desk.accounts.every()}
    return f"At most {desk.sessions.cap} sessions may be starting or live at once.\n" + "".join(
        f"Session {session.number}: {session.group.name}, hosted by {emails[session.host]}, started "
        f"{_minute(session.started_at)}.\n"
        for session in desk.sessions.on_the_way_or_live()
    )


def _end(desk: FrontDesk, words: argparse.Namespace) -> str:
    if not desk.sessions.end_number(SessionNumber(words.session)):
        sys.exit(f"No session {words.session} is starting or live. scripts/desk sessions lists every one.")
    return f"Session {words.session} is ending: its Host pays no more, and its Phones hear so within seconds.\n"


def _log(desk: FrontDesk, words: argparse.Namespace) -> str:
    start = desk.sessions.failed_start("newest" if words.session is None else SessionNumber(words.session))
    if start is None:
        sys.exit("No such log is kept. Only a session that isn't ready, or never was, keeps its GPU's log.")
    return (
        f"Session {start.number}: {start.group_name}, on an {start.card}, started "
        f"{_minute(start.started_at)}.\n{start.logged}"
    )


def _cap(desk: FrontDesk, words: argparse.Namespace) -> str:
    desk.sessions.cap = words.cap
    return f"At most {words.cap} sessions may now be starting or live at once.\n"


def _voices(desk: FrontDesk, _words: argparse.Namespace) -> str:
    return "".join(
        f"Group {group.id}, {group.name}: "
        f"{', '.join(sorted(kept.voice.name for kept in desk.groups.voices(group.id))) or 'no voices'}\n"
        for group in desk.groups.every()
    )


def _forget(desk: FrontDesk, words: argparse.Namespace) -> str:
    group, name = GroupId(words.group), " ".join(words.name)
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
    try:
        cents = Decimal(amount.removeprefix("$")) * 100
    except InvalidOperation:
        raise argparse.ArgumentTypeError(f"{amount} isn't an amount of dollars") from None
    if not cents.is_finite() or cents <= 0 or cents != cents.to_integral_value():
        raise argparse.ArgumentTypeError(f"{amount} isn't a whole number of cents above nothing")
    return int(cents)


def _with_email(desk: FrontDesk, email: str) -> Account:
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
    return f"{moment.day} {moment:%b %Y %H:%M} UTC"
