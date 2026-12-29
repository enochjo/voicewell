import argparse
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation

import httpx2

from voicewell.front_desk.accounts import Account
from voicewell.front_desk.credits import Receipt, Statement
from voicewell.front_desk.database import SessionNumber
from voicewell.front_desk.groups import GroupId
from voicewell.front_desk.main import FrontDesk, assembled, real_outside
from voicewell.shared.desk_link import ForgetVoice
from voicewell.shared.money import dollars
from voicewell.shared.settings import read_command


def main() -> None:
    print(desk_command(sys.argv[1:], assembled(real_outside(httpx2.AsyncHTTPTransport))), end="")


def desk_command(arguments: Sequence[str], desk: FrontDesk) -> str:
    commands = _Commands()
    commands.add(
        "accounts",
        _NoWords,
        lambda desk, _words: _accounts(desk),
        purpose="every Account, with its Credits, its Gifts and any refund Stripe hasn't confirmed",
    )
    receipts = commands.add(
        "receipts", _OfAccount, _receipts, purpose="every Receipt of the sessions an Account hosted, newest first"
    )
    receipts.add_argument("email", help="the Account's Google email, as accounts shows it")
    for name, purpose, answer in (
        ("gift", "give an Account a Gift", _gift),
        ("take-back", "take back an Account's unspent Gifts", _take_back),
    ):
        gift = commands.add(name, _GiftOf, answer, purpose=purpose)
        gift.add_argument("email", help="the Account's Google email, as accounts shows it")
        gift.add_argument("amount", help="in dollars, such as 5 or 2.50")
        gift.add_argument("note", nargs="+", help="why, kept with it")
    commands.add(
        "sessions",
        _NoWords,
        lambda desk, _words: _sessions(desk),
        purpose="every session starting or live, and the most there may be at once",
    )
    end = commands.add(
        "end", _OfSession, _end, purpose="end a session, which charges its Host and makes its Receipt as usual"
    )
    end.add_argument("session", help="the session's number, as sessions shows it")
    log = commands.add(
        "log", _OfAnySession, _log, purpose="what the GPU of a session that isn't ready, or never was, logged"
    )
    log.add_argument("session", nargs="?", help="the session's number; the newest such if left out")
    cap = commands.add("cap", _Cap, _cap, purpose="set the most sessions that may be starting or live at once")
    cap.add_argument("cap", help="0 lets no session start")
    commands.add(
        "voices",
        _NoWords,
        lambda desk, _words: _voices(desk),
        purpose="every Group, with the Voice names it remembers",
    )
    forget = commands.add("forget", _VoiceNamed, _forget, purpose="forget a Group's voice for good, at once")
    forget.add_argument("group", help="the Group's number, as voices shows it")
    forget.add_argument("name", nargs="+", help="the voice's Voice name, exactly as voices shows it")
    return commands.answer(arguments, desk)


@dataclass(frozen=True)
class _Chosen:
    subcommand: str


@dataclass(frozen=True)
class _NoWords:
    pass


@dataclass(frozen=True)
class _OfAccount:
    email: str


@dataclass(frozen=True)
class _GiftOf:
    email: str
    amount: str
    note: tuple[str, ...]


@dataclass(frozen=True)
class _OfSession:
    session: SessionNumber


@dataclass(frozen=True)
class _OfAnySession:
    session: SessionNumber | None


@dataclass(frozen=True)
class _Cap:
    cap: int


@dataclass(frozen=True)
class _VoiceNamed:
    group: GroupId
    name: tuple[str, ...]


class _Commands:
    def __init__(self) -> None:
        self._parser = argparse.ArgumentParser(
            prog="scripts/desk", description="The owner's way to run the Front desk."
        )
        self._subcommands = self._parser.add_subparsers(dest="subcommand", required=True)
        self._answers: dict[str, Callable[[FrontDesk, argparse.Namespace], str]] = {}

    def add[Words](
        self, name: str, words: type[Words], answer: Callable[[FrontDesk, Words], str], *, purpose: str
    ) -> argparse.ArgumentParser:
        parser = self._subcommands.add_parser(name, help=purpose)
        self._answers[name] = lambda desk, said: answer(desk, read_command(parser, said, words))
        return parser

    def answer(self, arguments: Sequence[str], desk: FrontDesk) -> str:
        said = self._parser.parse_args(arguments)
        return self._answers[read_command(self._parser, said, _Chosen).subcommand](desk, said)


def _accounts(desk: FrontDesk) -> str:
    named = [(f"{account.email} ({account.name})", account.id) for account in desk.accounts.every()]
    deleted = [(f"Deleted Account {account}", account) for account in desk.credits.closed()]
    return "".join(f"{who}: {_money(desk.credits.statement(id_))}" for who, id_ in [*named, *deleted])


def _receipts(desk: FrontDesk, words: _OfAccount) -> str:
    money = desk.credits.statement(_with_email(desk, words.email).id)
    return "".join(f"{_receipt(receipt)}\n\n" for receipt in money.receipts)


def _gift(desk: FrontDesk, words: _GiftOf) -> str:
    account = _with_email(desk, words.email)
    cents = _cents(words.amount)
    now = desk.credits.give_gift(account.id, cents, " ".join(words.note))
    return f"Gave {account.email} a Gift of {dollars(cents)}. {_credits_now(now)}"


def _take_back(desk: FrontDesk, words: _GiftOf) -> str:
    account = _with_email(desk, words.email)
    back = desk.credits.take_back_gift(account.id, _cents(words.amount), " ".join(words.note))
    return f"Took back {back.taken} of {account.email}'s Gifts. {_credits_now(back.left)}"


def _sessions(desk: FrontDesk) -> str:
    emails = {account.id: account.email for account in desk.accounts.every()}
    return f"At most {desk.sessions.cap} sessions may be starting or live at once.\n" + "".join(
        f"Session {session.number}: {session.group_name}, hosted by {emails[session.host]}, started "
        f"{_minute(session.started_at)}.\n"
        for session in desk.sessions.listed()
    )


def _end(desk: FrontDesk, words: _OfSession) -> str:
    if not desk.sessions.end_number(words.session):
        sys.exit(f"No session {words.session} is starting or live. scripts/desk sessions lists every one.")
    return f"Session {words.session} is ending: its Host pays no more, and its Phones hear so within seconds.\n"


def _log(desk: FrontDesk, words: _OfAnySession) -> str:
    start = desk.sessions.failed_start("newest" if words.session is None else words.session)
    if start is None:
        sys.exit("No such log is kept. Only a session that isn't ready, or never was, keeps its GPU's log.")
    return (
        f"Session {start.number}: {start.group_name}, on an {start.card}, started "
        f"{_minute(start.started_at)}.\n{start.logged}"
    )


def _cap(desk: FrontDesk, words: _Cap) -> str:
    desk.sessions.allow_at_most(words.cap)
    return f"At most {words.cap} sessions may now be starting or live at once.\n"


def _voices(desk: FrontDesk) -> str:
    return "".join(
        f"Group {group.id}, {group.name}: "
        f"{', '.join(sorted(kept.voice.name for kept in desk.groups.voices(group.id)) or ['no voices'])}\n"
        for group in desk.groups.every()
    )


def _forget(desk: FrontDesk, words: _VoiceNamed) -> str:
    group, name = words.group, " ".join(words.name)
    going = [kept.voice.id for kept in desk.groups.voices(group) if kept.voice.name == name]
    if not going:
        sys.exit(f"Group {group} remembers no voice named {name}. scripts/desk voices lists every one.")
    for voice in going:
        desk.groups.change_voice(group, ForgetVoice(voice, version=None))
    return f"Group {group} has forgotten {name}.\n"


def _cents(amount: str) -> int:
    try:
        cents = Decimal(amount.removeprefix("$")) * 100
    except InvalidOperation:
        sys.exit(f"{amount} isn't an amount of dollars")
    if not cents.is_finite() or cents <= 0 or cents != cents.to_integral_value():
        sys.exit(f"{amount} isn't a whole number of cents above nothing")
    return int(cents)


def _with_email(desk: FrontDesk, email: str) -> Account:
    found = next((account for account in desk.accounts.every() if account.email == email), None)
    if found is None:
        sys.exit(f"No Account has the email {email}. scripts/desk accounts lists every Account.")
    return found


def _credits_now(money: Statement) -> str:
    return f"Their Credits are now {money.credits}.\n"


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
