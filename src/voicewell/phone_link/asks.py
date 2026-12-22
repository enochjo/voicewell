"""Both ends of every ask the Front desk answers from a Phone page, with every answer each may get."""

import typing
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Literal, Protocol, TypeAliasType
from urllib.parse import unquote

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import BaseRoute, Route

from voicewell.phone_link.reading_rule import as_sent, read_exactly
from voicewell.phone_link.receipt import Receipt


@dataclass(frozen=True)
class Ask[Jobs, Answer]:
    """One ask over the web, a Phone page ask or a Front desk ask: where it is asked and the job that answers it. Its
    answers are every answer that job may give, each named by its kind. Building an ask registers it nowhere."""

    # Where the ask is made, under the asked program's address.
    path: str
    # Answers the ask, given the headers it arrived with, from the jobs handed to its end, with one of its answers.
    answered_by: Callable[[Jobs, Mapping[str, str]], Awaitable[Answer]]

    @property
    def method(self) -> Literal["POST"]:
        """How every ask is made."""
        return "POST"

    @property
    def name(self) -> str:
        """The ask's name, taken from the job that answers it."""
        return self.answered_by.__name__.removeprefix("_")

    @property
    def answers(self) -> TypeAliasType | type:
        """Every answer the ask may get, as its job declares them."""
        answers = typing.get_type_hints(self.answered_by)["return"]
        assert isinstance(answers, TypeAliasType | type), f"{self.name} doesn't answer with a dataclass or type alias"
        return answers

    def read(self, text: str) -> Answer:
        """The answer in `text`, as received. Raises ValueError when `text` isn't exactly one of the answers."""
        answer = read_exactly(text, self.answers)
        if answer is None:
            raise ValueError(f"not an answer to {self.method} {self.path}: {text!r}")
        return typing.cast(Answer, answer)


# The status an ask that isn't let in is answered with.
NOT_LET_IN_STATUS = 401


def answering[Jobs](asks: Iterable[Ask[Jobs, Any]], jobs: Jobs, let_in: Callable[[Request], bool]) -> list[BaseRoute]:
    """The routes that answer each of `asks` at its own place, from `jobs`. An ask `let_in` refuses gets a refusal and
    no answer, and reaches no job."""

    def route(ask: Ask[Jobs, Any]) -> BaseRoute:
        async def answer(request: Request) -> Response:
            if not let_in(request):
                return Response(status_code=NOT_LET_IN_STATUS)
            return JSONResponse(as_sent(await ask.answered_by(jobs, request.headers)))

        return Route(ask.path, answer, methods=[ask.method])

    return [route(ask) for ask in asks]


@dataclass(frozen=True)
class Starting:
    """That the session is starting or live, with the `mark` the Phone keeps to follow its start and get in: the Host
    mark on the Phone that started it, `hosting` it, and on any other a mark that lets it in as a Guest. From this first
    answer it carries the session's Session address and the `invite` its Invite link carries, which lets any Phone in as
    a Guest's while the session starts or runs, so the Host can invite people during the wait."""

    mark: str
    hosting: bool
    session_address: str
    invite: str
    kind: Literal["starting"] = "starting"


@dataclass(frozen=True)
class AllRoomsBusy:
    """That no session was started, and nothing rented, because as many sessions as may run at once already do."""

    kind: Literal["all_rooms_busy"] = "all_rooms_busy"


@dataclass(frozen=True)
class GettingAGpu:
    """That the session's GPU isn't running yet, its start-up having run `elapsed_seconds` of the `expected_seconds`
    recent start-ups took."""

    expected_seconds: int
    elapsed_seconds: int
    kind: Literal["getting_a_gpu"] = "getting_a_gpu"


@dataclass(frozen=True)
class SettingUp:
    """That the session's GPU is running, and the session on it isn't ready yet, its start-up having run
    `elapsed_seconds` of the `expected_seconds` recent start-ups took."""

    expected_seconds: int
    elapsed_seconds: int
    kind: Literal["setting_up"] = "setting_up"


@dataclass(frozen=True)
class WayIn:
    """What sends the Host's Phone into its session: where it connects, the Session address, and the Host pass it
    arrives with, which works once."""

    session_address: str
    host_pass: str
    kind: Literal["way_in"] = "way_in"


@dataclass(frozen=True)
class GuestWayIn:
    """What sends a Guest's Phone into the session: where it connects, the Session address, and the session's invite
    it arrives with."""

    session_address: str
    invite: str
    kind: Literal["guest_way_in"] = "guest_way_in"


@dataclass(frozen=True)
class StartFailed:
    """That a session couldn't start, with `why` in words for the Host. No GPU was left running."""

    why: str
    kind: Literal["start_failed"] = "start_failed"


@dataclass(frozen=True)
class SessionGone:
    """That the mark asked with is for no session starting or live now, as once its session has ended."""

    kind: Literal["session_gone"] = "session_gone"


@dataclass(frozen=True)
class StartEnded:
    """That the session the Host asked to end while it started is ending: its GPU, and its billing, stop."""

    kind: Literal["start_ended"] = "start_ended"


@dataclass(frozen=True)
class ReceiptKept:
    """The Receipt of the ended session whose Host mark was asked with."""

    receipt: Receipt
    kind: Literal["receipt_kept"] = "receipt_kept"


@dataclass(frozen=True)
class ReceiptNotYet:
    """That the mark asked with is the Host mark of no session with a Receipt yet: one still starting or live, one just
    ended but not yet found ended, or none."""

    kind: Literal["receipt_not_yet"] = "receipt_not_yet"


# Every answer to asking for an ended session's Receipt.
type ReceiptAnswer = ReceiptKept | ReceiptNotYet


# Every answer to ending a session while it starts: ending, or that the mark is the Host mark of no session starting or
# live.
type EndStartAnswer = StartEnded | SessionGone


# Every answer to starting a session: the mark the Phone keeps, or why it may not start one or couldn't.
type SessionStart = Starting | AllRoomsBusy | StartFailed


# Every answer to how a start is going: on its way, the Phone's way in once ready, or that it won't be.
type StartProgress = GettingAGpu | SettingUp | WayIn | GuestWayIn | StartFailed | SessionGone


@dataclass(frozen=True)
class SignedIn:
    """That the Phone is signed in, as `name`, with `mark`, which it sends to be known as signed in, until it signs
    out; with its Account's `credits`; the amount `refundable` now, or none; the `history` of its Credits, each line in
    words, newest first; the Receipt of every session it hosted, newest first; and each offer Buy makes, by its place."""

    mark: str
    name: str
    credits: str
    refundable: str | None
    history: tuple[str, ...]
    receipts: tuple[Receipt, ...]
    buy_offers: tuple[str, ...]
    kind: Literal["signed_in"] = "signed_in"


@dataclass(frozen=True)
class SignedOut:
    """That the Phone isn't signed in, and signs in with Google's sign-in button for the client `google_client_id`."""

    google_client_id: str
    kind: Literal["signed_out"] = "signed_out"


# Every answer to an ask of whether a Phone is signed in, signing in, or signing out.
type SignInState = SignedIn | SignedOut


@dataclass(frozen=True)
class Groups:
    """The Groups an Account is a Member of, in the order made: each one's permanent id in `ids`, and its name at the
    same place in `names`."""

    ids: tuple[str, ...]
    names: tuple[str, ...]
    kind: Literal["groups"] = "groups"


@dataclass(frozen=True)
class GroupMade:
    """That a Group named `name` was made, with the permanent id `group`, its maker its only Member."""

    group: str
    name: str
    kind: Literal["group_made"] = "group_made"


@dataclass(frozen=True)
class BecameAMember:
    """That the Account is a Member of the Group named `name`, with the permanent id `group`, the Group of the session
    its Phone is in."""

    group: str
    name: str
    kind: Literal["became_a_member"] = "became_a_member"


@dataclass(frozen=True)
class MembershipRefused:
    """That the Account didn't become a Member, with `why` in words for the Guest."""

    why: str
    kind: Literal["membership_refused"] = "membership_refused"


# Every answer to becoming a Member of a session's Group.
type BecomeAMemberAnswer = BecameAMember | MembershipRefused


@dataclass(frozen=True)
class CheckoutOpened:
    """Where the Phone pays for Credits: Stripe's Checkout page at `address`, which comes back to the Phone page."""

    address: str
    kind: Literal["checkout_opened"] = "checkout_opened"


# The answer to tapping Buy.
type BuyAnswer = CheckoutOpened


@dataclass(frozen=True)
class Refunded:
    """That the Account's unused bought Credits are refunded to the cards they were paid with, all of them and no Gifts,
    as `text` says in words."""

    text: str
    kind: Literal["refunded"] = "refunded"


@dataclass(frozen=True)
class RefundHeld:
    """That the refund is made once the session the Account is hosting ends."""

    kind: Literal["refund_held"] = "refund_held"


# Every answer to tapping Refund.
type RefundAnswer = Refunded | RefundHeld


@dataclass(frozen=True)
class AccountDeleted:
    """That the Account is deleted: its unused bought Credits refunded, and every Phone signed in to it signed out."""

    kind: Literal["account_deleted"] = "account_deleted"


@dataclass(frozen=True)
class DeletionHeld:
    """That the Account is deleted once the session it is hosting ends."""

    kind: Literal["deletion_held"] = "deletion_held"


# Every answer to deleting an Account.
type DeleteAccountAnswer = AccountDeleted | DeletionHeld


# The answer to an ask for an Account's Groups.
type GroupsAnswer = Groups

# The answer to making a Group.
type MakeGroupAnswer = GroupMade


class FrontDeskJobs(Protocol):
    """The jobs that answer the Front desk's asks, one per ask."""

    async def start_session(self, sign_in_mark: str, group: str) -> SessionStart:
        """Starts a session for `group` from the Phone signed in with `sign_in_mark`, or joins the Group's one starting
        or live, and answers at once with the mark the Phone keeps, or why it may not start one."""
        ...

    async def start_progress(self, mark: str) -> StartProgress:
        """How the start of the session `mark` is for is going, or the Phone's way in once it is ready. An Invite link's
        invite is a Guest's mark."""
        ...

    async def end_start(self, mark: str) -> EndStartAnswer:
        """Ends the session whose Host mark is `mark` while it starts, or once ready, so its GPU and billing stop."""
        ...

    async def session_receipt(self, mark: str) -> ReceiptAnswer:
        """The Receipt of the ended session whose Host mark is `mark`, once it is found ended and charged."""
        ...

    async def joinable_group(self, session_address: str, invite: str) -> str | None:
        """The permanent id of the Group of the session at `session_address` whose invite is `invite`, while it is live
        or just after it ends, or None when no such session there has that invite."""
        ...

    async def refund(self, sign_in_mark: str) -> RefundAnswer:
        """Refunds all the unused bought Credits of the Account the Phone signed in with `sign_in_mark` is signed in to,
        or once the sessions it is hosting end."""
        ...

    async def delete_account(self, sign_in_mark: str) -> DeleteAccountAnswer:
        """Deletes the Account the Phone signed in with `sign_in_mark` is signed in to, refunding its unused bought
        Credits, or does so once the sessions it is hosting end."""
        ...


class AccountJobs(Protocol):
    """The jobs that answer the Phone page's asks of signing in, one per ask."""

    async def signed_in(self, mark: str) -> SignInState:
        """Whether a Phone sending `mark` is signed in, as whom."""
        ...

    async def sign_in(self, google_id_token: str) -> SignInState:
        """Signs in the Phone that Google's sign-in button gave `google_id_token`, or refuses as signed out."""
        ...

    async def sign_out(self, mark: str) -> SignInState:
        """Signs out the Phone sending `mark`, which no longer works anywhere."""
        ...

    def account_of(self, mark: str) -> object | None:
        """The Account a Phone sending `mark` is signed in to, or None when it isn't signed in."""
        ...

    def is_a_member(self, mark: str, group: str) -> bool:
        """Whether a Phone sending `mark` is signed in to a Member of the Group whose permanent id is `group`."""
        ...

    async def groups(self, mark: str) -> Groups:
        """The Groups of the Account a Phone sending `mark` is signed in to, or none when it isn't signed in."""
        ...

    async def make_group(self, mark: str, name: str) -> GroupMade:
        """Makes a Group named `name` whose only Member is the Account a Phone sending `mark` is signed in to."""
        ...

    def may_buy(self, mark: str, offer: str) -> bool:
        """Whether a Phone sending `mark` is signed in to an Account that is offered Buy, and `offer` is one's place."""
        ...

    async def buy(self, mark: str, offer: str) -> BuyAnswer:
        """Opens a Stripe Checkout page where the Account a Phone sending `mark` is signed in to pays for the offer at
        the place `offer`, as may_buy allows."""
        ...

    async def become_a_member(self, mark: str, group: str) -> BecomeAMemberAnswer:
        """Makes the Account a Phone sending `mark` is signed in to a Member of the Group whose permanent id is
        `group`, with no approval, as it is that Group's session the Phone is in."""
        ...


# The jobs of the Front desk and of Accounts, for an ask that needs both.
type BothJobs = tuple[FrontDeskJobs, AccountJobs]

# One ask the Phone page makes of the Front desk.
type PhonePageAsk[Answer] = Ask[FrontDeskJobs, Answer] | Ask[AccountJobs, Answer] | Ask[BothJobs, Answer]


# The header a Phone asking how its start is going carries its mark in.
MARK_HEADER = "Start-Mark"


# The header starting a session carries the permanent id of the Group it is for in.
GROUP_HEADER = "Group"

# The header making a Group carries its name in, as typed, percent-encoded as UTF-8 so any script travels.
GROUP_NAME_HEADER = "Group-Name"


async def _start_session(jobs: FrontDeskJobs, headers: Mapping[str, str]) -> SessionStart:
    return await jobs.start_session(headers.get(SIGN_IN_HEADER, ""), headers.get(GROUP_HEADER, ""))


async def _start_progress(jobs: FrontDeskJobs, headers: Mapping[str, str]) -> StartProgress:
    return await jobs.start_progress(headers.get(MARK_HEADER, ""))


async def _end_start(jobs: FrontDeskJobs, headers: Mapping[str, str]) -> EndStartAnswer:
    return await jobs.end_start(headers.get(MARK_HEADER, ""))


async def _session_receipt(jobs: FrontDeskJobs, headers: Mapping[str, str]) -> ReceiptAnswer:
    return await jobs.session_receipt(headers.get(MARK_HEADER, ""))


# The header a signed-in Phone carries its sign-in mark in, starting a session or asking whether it is signed in.
SIGN_IN_HEADER = "Sign-In-Mark"

# The header signing in carries the ID token Google's sign-in button gave the Phone in.
GOOGLE_ID_TOKEN_HEADER = "Google-Id-Token"


# The headers becoming a Member carries the Session address of the session the Phone is in, and the invite that let it
# in, in: together they show the Phone is in that live session.
SESSION_ADDRESS_HEADER = "Session-Address"
INVITE_HEADER = "Invite"


async def _account(jobs: AccountJobs, headers: Mapping[str, str]) -> SignInState:
    return await jobs.signed_in(headers.get(SIGN_IN_HEADER, ""))


async def _sign_in(jobs: AccountJobs, headers: Mapping[str, str]) -> SignInState:
    return await jobs.sign_in(headers.get(GOOGLE_ID_TOKEN_HEADER, ""))


async def _sign_out(jobs: AccountJobs, headers: Mapping[str, str]) -> SignInState:
    return await jobs.sign_out(headers.get(SIGN_IN_HEADER, ""))


async def _groups(jobs: AccountJobs, headers: Mapping[str, str]) -> GroupsAnswer:
    return await jobs.groups(headers.get(SIGN_IN_HEADER, ""))


async def _make_group(jobs: AccountJobs, headers: Mapping[str, str]) -> MakeGroupAnswer:
    return await jobs.make_group(headers.get(SIGN_IN_HEADER, ""), unquote(headers.get(GROUP_NAME_HEADER, "")))


# The header tapping Buy carries the place of the offer tapped in, among those SignedIn lists, such as 0.
BUY_OFFER_HEADER = "Buy-Offer"


async def _buy(jobs: AccountJobs, headers: Mapping[str, str]) -> BuyAnswer:
    return await jobs.buy(headers.get(SIGN_IN_HEADER, ""), headers.get(BUY_OFFER_HEADER, ""))


async def _become_a_member(jobs: BothJobs, headers: Mapping[str, str]) -> BecomeAMemberAnswer:
    renting, accounts = jobs
    group = await renting.joinable_group(headers.get(SESSION_ADDRESS_HEADER, ""), headers.get(INVITE_HEADER, ""))
    if group is None:
        return MembershipRefused("Only someone in a session, or just after it ends, can join its Group.")
    return await accounts.become_a_member(headers.get(SIGN_IN_HEADER, ""), group)


async def _refund(jobs: FrontDeskJobs, headers: Mapping[str, str]) -> RefundAnswer:
    return await jobs.refund(headers.get(SIGN_IN_HEADER, ""))


async def _delete_account(jobs: FrontDeskJobs, headers: Mapping[str, str]) -> DeleteAccountAnswer:
    return await jobs.delete_account(headers.get(SIGN_IN_HEADER, ""))


# Whether the Phone is signed in, asked as the Phone page opens.
ACCOUNT: Ask[AccountJobs, SignInState] = Ask("/account", _account)

# Signing in, with the ID token Google's sign-in button gave the Phone.
SIGN_IN: Ask[AccountJobs, SignInState] = Ask("/sign-in", _sign_in)

# Signing out.
SIGN_OUT: Ask[AccountJobs, SignInState] = Ask("/sign-out", _sign_out)

# The signed-in Phone's Groups, one of which Start is for.
GROUPS: Ask[AccountJobs, GroupsAnswer] = Ask("/groups", _groups)

# Making a Group at Start, with the name typed.
MAKE_GROUP: Ask[AccountJobs, MakeGroupAnswer] = Ask("/groups/new", _make_group)

# A Guest's Phone, signed in, making its Account a Member of the Group of the live session it is in.
BECOME_A_MEMBER: Ask[BothJobs, BecomeAMemberAnswer] = Ask("/groups/join", _become_a_member)

# Tapping Buy for an amount: answered with the Stripe Checkout page the Phone pays on.
BUY: Ask[AccountJobs, BuyAnswer] = Ask("/buy", _buy)

# Tapping Refund: all the Account's unused bought Credits back to the cards they were paid with.
REFUND: Ask[FrontDeskJobs, RefundAnswer] = Ask("/refund", _refund)

# Deleting the Account: its unused bought Credits refunded, its Groups left, its money record kept as no one's.
DELETE_ACCOUNT: Ask[FrontDeskJobs, DeleteAccountAnswer] = Ask("/account/delete", _delete_account)

# Starting a session for a Group: answered at once with the mark the Phone keeps to follow the start.
START_SESSION: Ask[FrontDeskJobs, SessionStart] = Ask("/sessions", _start_session)

# How a start is going, asked with the Phone's mark, until it answers with the Phone's way in or that it won't come.
START_PROGRESS: Ask[FrontDeskJobs, StartProgress] = Ask("/sessions/progress", _start_progress)

# The Host's End session while the session starts, asked with the Host mark: stops its GPU and its billing.
END_START: Ask[FrontDeskJobs, EndStartAnswer] = Ask("/sessions/end", _end_start)

# The Receipt of the session the Host's page ended in, as Ended shows it.
SESSION_RECEIPT: Ask[FrontDeskJobs, ReceiptAnswer] = Ask("/sessions/receipt", _session_receipt)

# Every Phone page ask, in the order defined, each answered by the Front desk and carried by the browser half.
PHONE_PAGE_ASKS: tuple[PhonePageAsk[Any], ...] = (
    ACCOUNT,
    SIGN_IN,
    SIGN_OUT,
    GROUPS,
    MAKE_GROUP,
    BECOME_A_MEMBER,
    BUY,
    REFUND,
    DELETE_ACCOUNT,
    START_SESSION,
    START_PROGRESS,
    END_START,
    SESSION_RECEIPT,
)


def _anyone(request: Request) -> bool:
    # Each such ask answers only what its marks open.
    return True


def answering_at_the_front_desk(jobs: FrontDeskJobs, accounts: AccountJobs) -> list[BaseRoute]:
    """Every Phone page ask's route. A start signed in is let in only for its Account's Groups
    (signed out, it's told to sign in); Groups made or joined, Refund or deleting, only signed in; Buy only if offered; others, anyone."""

    def may_start(request: Request) -> bool:
        mark = request.headers.get(SIGN_IN_HEADER, "")
        return accounts.account_of(mark) is None or accounts.is_a_member(mark, request.headers.get(GROUP_HEADER, ""))

    def signed_in(request: Request) -> bool:
        return accounts.account_of(request.headers.get(SIGN_IN_HEADER, "")) is not None

    return [
        *answering((ACCOUNT, SIGN_IN, SIGN_OUT, GROUPS), accounts, _anyone),
        *answering((MAKE_GROUP,), accounts, signed_in),
        *answering((BECOME_A_MEMBER,), (jobs, accounts), signed_in),
        *answering(
            (BUY,),
            accounts,
            lambda request: accounts.may_buy(
                request.headers.get(SIGN_IN_HEADER, ""), request.headers.get(BUY_OFFER_HEADER, "")
            ),
        ),
        *answering((REFUND, DELETE_ACCOUNT), jobs, signed_in),
        *answering((START_SESSION,), jobs, may_start),
        *answering((START_PROGRESS, END_START, SESSION_RECEIPT), jobs, _anyone),
    ]
