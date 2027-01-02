import argparse
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

import httpx2

from voicewell.front_desk.accounts import Account
from voicewell.front_desk.credits import Cents, Statement
from voicewell.front_desk.gpu_starts import GpuStart
from voicewell.front_desk.ids import SessionNumber
from voicewell.front_desk.main import FrontDesk, assembled, real_outside
from voicewell.gpus import card_shown
from voicewell.hosting.groups import ForgetWhateverIsKept, GroupId
from voicewell.hosting.page_asks import Receipt
from voicewell.shared.gpu_steps import Step

_STEPS_SHOWN: Mapping[Step, str] = {"running": "running", "installed": "installed", "loaded": "models loaded"}


class _Asked(argparse.Namespace):
    answered_by: Callable[[FrontDesk, Mapping[str, object]], str]


@dataclass(frozen=True)
class _Nothing:
    pass


@dataclass(frozen=True)
class _AnAccount:
    email: str


@dataclass(frozen=True)
class _AGift:
    email: str
    amount: Cents
    note: Sequence[str]


@dataclass(frozen=True)
class _ASession:
    session: SessionNumber


@dataclass(frozen=True)
class _WhichLog:
    session: SessionNumber | None


@dataclass(frozen=True)
class _ACap:
    cap: int


@dataclass(frozen=True)
class _AVoice:
    group: GroupId
    name: Sequence[str]


def main() -> None:
    print(desk_command(sys.argv[1:], assembled(real_outside(httpx2.AsyncHTTPTransport))), end="")


def desk_command(arguments: Sequence[str], desk: FrontDesk) -> str:
    asked = _parser().parse_args(arguments, _Asked())
    return asked.answered_by(desk, {name: typed for name, typed in vars(asked).items() if name != "answered_by"})


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="scripts/desk", description="The owner's way to run the Front desk.")
    subcommands = parser.add_subparsers(required=True)

    def added[Words](
        name: str, typed: type[Words], answered_by: Callable[[FrontDesk, Words], str], *, purpose: str
    ) -> argparse.ArgumentParser:
        subcommand = subcommands.add_parser(name, help=purpose)
        subcommand.set_defaults(answered_by=lambda desk, words: answered_by(desk, typed(**words)))
        return subcommand

    added(
        "accounts",
        _Nothing,
        _accounts,
        purpose="every Account, with its Credits, its Gifts and any refund Stripe hasn't confirmed",
    )
    receipts = added(
        "receipts", _AnAccount, _receipts, purpose="every Receipt of the sessions an Account hosted, newest first"
    )
    receipts.add_argument("email", help="the Account's Google email, as accounts shows it")
    for name, purpose, answered_by in (
        ("gift", "give an Account a Gift", _gift),
        ("take-back", "take back an Account's unspent Gifts", _take_back),
    ):
        gift = added(name, _AGift, answered_by, purpose=purpose)
        gift.add_argument("email", help="the Account's Google email, as accounts shows it")
        gift.add_argument("amount", type=_amount, help="in dollars, such as 5 or 2.50")
        gift.add_argument("note", nargs="+", help="why, kept with it")
    added("sessions", _Nothing, _sessions, purpose="every session starting or live, and the most there may be at once")
    end = added("end", _ASession, _end, purpose="end a session, which charges its Host and makes its Receipt as usual")
    end.add_argument("session", type=_session_number, help="the session's number, as sessions shows it")
    log = added("log", _WhichLog, _log, purpose="what the GPU of a session that isn't ready, or never was, logged")
    log.add_argument(
        "session", type=_session_number, nargs="?", help="the session's number; the newest such if left out"
    )
    cap = added("cap", _ACap, _cap, purpose="set the most sessions that may be starting or live at once")
    cap.add_argument("cap", type=_whole_number, help="0 lets no session start")
    added("starts", _Nothing, _starts, purpose="how every GPU rented on the RunPod account started, newest first")
    added("voices", _Nothing, _voices, purpose="every Group, with the Voice names it remembers")
    forget = added("forget", _AVoice, _forget, purpose="forget a Group's voice for good, at once")
    forget.add_argument("group", type=_group_id, help="the Group's number, as voices shows it")
    forget.add_argument("name", nargs="+", help="the voice's Voice name, exactly as voices shows it")
    return parser


def _accounts(desk: FrontDesk, _words: _Nothing) -> str:
    named = [(f"{account.email} ({account.name})", account.id) for account in desk.accounts.every()]
    deleted = [(f"Deleted Account {account}", account) for account in desk.credits.closed()]
    return "".join(f"{who}: {_money(desk.credits.statement(id_))}" for who, id_ in [*named, *deleted])


def _receipts(desk: FrontDesk, words: _AnAccount) -> str:
    money = desk.credits.statement(_with_email(desk, words.email).id)
    return "".join(f"{_receipt(receipt)}\n\n" for receipt in money.receipts)


def _gift(desk: FrontDesk, words: _AGift) -> str:
    account = _with_email(desk, words.email)
    now = desk.credits.give_gift(account.id, words.amount, " ".join(words.note))
    return f"Gave {account.email} a Gift of {words.amount}. {_credits_now(now)}"


def _take_back(desk: FrontDesk, words: _AGift) -> str:
    account = _with_email(desk, words.email)
    back = desk.credits.take_back_gift(account.id, words.amount, " ".join(words.note))
    return f"Took back {back.taken} of {account.email}'s Gifts. {_credits_now(back.left)}"


def _sessions(desk: FrontDesk, _words: _Nothing) -> str:
    emails = {account.id: account.email for account in desk.accounts.every()}
    return f"At most {desk.sessions.cap} sessions may be starting or live at once.\n" + "".join(
        f"Session {session.number}: {session.group_name}, hosted by {emails[session.host]}, started "
        f"{_minute(session.started_at)}.\n"
        for session in desk.sessions.listed()
    )


def _end(desk: FrontDesk, words: _ASession) -> str:
    if not desk.sessions.end_number(words.session):
        sys.exit(f"No session {words.session} is starting or live. scripts/desk sessions lists every one.")
    return f"Session {words.session} is ending: its Host pays no more, and its Phones hear so within seconds.\n"


def _log(desk: FrontDesk, words: _WhichLog) -> str:
    start = desk.sessions.failed_start("newest" if words.session is None else words.session)
    if start is None:
        sys.exit("No such log is kept. Only a session that isn't ready, or never was, keeps its GPU's log.")
    return (
        f"Session {start.number}: {start.group_name}, on an {start.card}, started "
        f"{_minute(start.started_at)}.\n{start.logged}"
    )


def _cap(desk: FrontDesk, words: _ACap) -> str:
    desk.sessions.cap = words.cap
    return f"At most {words.cap} sessions may now be starting or live at once.\n"


def _starts(desk: FrontDesk, _words: _Nothing) -> str:
    return "".join(f"{_start(start)}\n" for start in desk.gpu_starts.newest_first())


def _voices(desk: FrontDesk, _words: _Nothing) -> str:
    return "".join(
        f"Group {group.id}, {group.name}: "
        f"{', '.join(sorted(kept.voice.name for kept in desk.groups.voices(group.id))) or 'no voices'}\n"
        for group in desk.groups.every()
    )


def _forget(desk: FrontDesk, words: _AVoice) -> str:
    group, name = words.group, " ".join(words.name)
    going = [kept.voice.id for kept in desk.groups.voices(group) if kept.voice.name == name]
    if not going:
        sys.exit(f"Group {group} remembers no voice named {name}. scripts/desk voices lists every one.")
    for voice in going:
        desk.groups.change_voice(group, ForgetWhateverIsKept(voice))
    return f"Group {group} has forgotten {name}.\n"


def _start(start: GpuStart) -> str:
    gpu = start.gpu

    def after(moment: datetime) -> str:
        return f"after {round((moment - gpu.rented_at).total_seconds())} s"

    came_to = [f"{_STEPS_SHOWN[each.step]} {after(each.at)}" for each in start.reached] or ["reached no step"]
    if start.session_came_to == "cancelled":
        came_to.append("cancelled")
    elif start.session_came_to is not None:
        came_to.append(f"live {after(start.session_came_to)}")
    came_to.append("still there" if start.is_still_there else f"last seen {after(start.seen_at)}")
    return (
        f"{_minute(gpu.rented_at)}: {gpu.name}, on machine {gpu.machine} in {gpu.data_center or 'a data center RunPod does not name'}, an "
        f"{card_shown(gpu.card)}: {', '.join(came_to)}."
    )


def _whole_number(typed: str) -> int:
    if not typed.isdecimal():
        raise argparse.ArgumentTypeError(f"{typed} isn't a whole number")
    return int(typed)


def _session_number(typed: str) -> SessionNumber:
    return SessionNumber(_whole_number(typed))


def _group_id(typed: str) -> GroupId:
    return GroupId(_whole_number(typed))


def _amount(typed: str) -> Cents:
    amount = Cents.typed(typed)
    if amount is None or amount.count <= 0:
        raise argparse.ArgumentTypeError(f"{typed} isn't an amount above nothing, such as 5 or 2.50")
    return amount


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
    heard_by = receipt.speech_models
    lines = [
        f"{receipt.group}, {_minute(receipt.started_at)}, {receipt.graphics_card} at {receipt.hourly_price} an hour",
        f"Speech models: CTC {heard_by.ctc}, LLM {heard_by.llm}",
        f"Start-up: {receipt.start_up_minutes} min, {receipt.start_up_cost}",
        f"Session: {receipt.session_minutes} min, {receipt.session_cost}",
        f"{receipt.translator} input: {receipt.input_tokens:,} tokens at {receipt.input_price} per million, {receipt.input_cost}",
        f"{receipt.translator} output: {receipt.output_tokens:,} tokens at {receipt.output_price} per million, {receipt.output_cost}",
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
