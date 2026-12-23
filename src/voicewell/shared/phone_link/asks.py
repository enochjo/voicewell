"""Both ends of every ask the Front desk answers from a Phone page, with every answer each may get."""

import typing
from base64 import b64decode
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Literal, Protocol, TypeAliasType
from urllib.parse import unquote

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import BaseRoute, Route

from voicewell.shared.phone_link.reading_rule import as_sent, read_exactly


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
    """That the session is starting or live. The Phone keeps `mark` to follow its start and get in: the Host mark it sent
    if it started the session, so is `hosting` it, and a Guest's otherwise. The `invite` its Invite link carries already
    lets any Phone in as a Guest's, so the Host can invite people during the wait."""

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
    """That the session's GPU isn't running yet. Its start-up has run `elapsed_seconds` of the `expected_seconds` recent
    ones took. The rest is what a page opened since the start needs to show the session, with the `invite` its Invite
    link carries."""

    expected_seconds: int
    elapsed_seconds: int
    group_name: str
    hosting: bool
    session_address: str
    invite: str
    kind: Literal["getting_a_gpu"] = "getting_a_gpu"


@dataclass(frozen=True)
class SettingUp:
    """That the session's GPU is running, but the session on it isn't ready yet, with the rest as in GettingAGpu."""

    expected_seconds: int
    elapsed_seconds: int
    group_name: str
    hosting: bool
    session_address: str
    invite: str
    kind: Literal["setting_up"] = "setting_up"


@dataclass(frozen=True)
class WayIn:
    """What sends the Host's Phone into its session: the Session address, where it connects, and the Host pass it arrives
    with, which works once. The session's Invite link carries `invite`."""

    session_address: str
    host_pass: str
    invite: str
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
    """That the mark asked with is for no session starting or live, or, when asked to end one, is no Host mark."""

    kind: Literal["session_gone"] = "session_gone"


@dataclass(frozen=True)
class SessionJustEnded:
    """That the session a Guest's mark is for has just ended. The Guest may still become a Member of its Group, with this
    Session address and `invite`."""

    session_address: str
    invite: str
    kind: Literal["session_just_ended"] = "session_just_ended"


@dataclass(frozen=True)
class StartEnded:
    """That the session ends and its GPU goes, whatever becomes of the Host's Phone."""

    kind: Literal["start_ended"] = "start_ended"


@dataclass(frozen=True)
class Receipt:
    """One ended session's Receipt. Its moments are in UTC, in ISO 8601, for the page to word in the phone's own time
    zone. Money is worded, such as $0.13, and Haiku's two prices are per million tokens. The start-up's cost and the
    session's add up to what the graphics card cost."""

    group: str
    started_at: str
    ended_at: str
    graphics_card: str
    hourly_price: str
    start_up_minutes: int
    start_up_cost: str
    session_minutes: int
    session_cost: str
    translator: str
    input_tokens: int
    input_price: str
    output_tokens: int
    output_price: str
    translation_cost: str
    total: str
    credits_before: str
    credits_after: str
    # Whether the session ended as its Host's Credits ran out.
    out_of_credits: bool


@dataclass(frozen=True)
class ReceiptKept:
    """The Receipt of the ended session whose Host mark was asked with."""

    receipt: Receipt
    kind: Literal["receipt_kept"] = "receipt_kept"


@dataclass(frozen=True)
class ReceiptNotYet:
    """That the mark asked with is the Host mark of no session known to have ended."""

    kind: Literal["receipt_not_yet"] = "receipt_not_yet"


# Every answer to asking for an ended session's Receipt.
type ReceiptAnswer = ReceiptKept | ReceiptNotYet


# Every answer to ending a session or its start: that it ends, or that the mark is no Host mark.
type EndStartAnswer = StartEnded | SessionGone


# Every answer to starting a session: the mark the Phone keeps, or why it may not start one or couldn't.
type SessionStart = Starting | AllRoomsBusy | StartFailed


# Every answer to how a start is going: on its way, the Phone's way in once ready, or that it won't be.
type StartProgress = GettingAGpu | SettingUp | WayIn | GuestWayIn | StartFailed | SessionGone | SessionJustEnded


@dataclass(frozen=True)
class BuyOffer:
    """What a buyer `pays`, such as $10, and the Credits that `gets` at Stripe's standard fee, such as $8.47."""

    pays: str
    gets: str


@dataclass(frozen=True)
class SignedIn:
    """That the Phone is signed in, as `name`. It sends `mark` to be known so, until it signs out. `refundable` is what a
    refund would pay back now, and `refunded` what was refunded since Credits were last bought. `receipts` are of ended
    sessions, newest first. `buy_terms` says what is taken from a payment before it becomes Credits."""

    mark: str
    name: str
    credits: str
    refundable: str | None
    refunded: str | None
    receipts: tuple[Receipt, ...]
    buy_offers: tuple[BuyOffer, ...]
    buy_terms: str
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
class EndSessionFirst:
    """That nothing was refunded or deleted, because a session the Account hosted is live or still closing down."""

    kind: Literal["end_session_first"] = "end_session_first"


# Every answer to tapping Refund or deleting an Account: how the Phone's sign-in then stands, or that nothing was done.
type RefundOrDeleteAnswer = SignInState | EndSessionFirst


# The answer to an ask for an Account's Groups.
type GroupsAnswer = Groups

# The answer to making a Group.
type MakeGroupAnswer = GroupMade


class FrontDeskJobs(Protocol):
    """The jobs that answer the Front desk's asks, one per ask."""

    async def start_session(self, sign_in_mark: str, group: str, mark: str) -> SessionStart:
        """Lets the Phone signed in with `sign_in_mark` join `group`'s session as a Guest or, if it has none, starts one
        with the Host mark `mark`; or says why not. One `mark` never starts two."""
        ...

    async def start_progress(self, mark: str) -> StartProgress:
        """How the start of the session `mark` is for is going, or the Phone's way in once it is ready. An Invite link's
        invite is a Guest's mark."""
        ...

    async def end_start(self, mark: str) -> EndStartAnswer:
        """Has the session whose Host mark is `mark` end and its GPU go, starting or live."""
        ...

    async def session_receipt(self, mark: str) -> ReceiptAnswer:
        """The Receipt of the session whose Host mark is `mark`, from moments after it ends."""
        ...

    async def joinable_group(self, session_address: str, invite: str) -> str | None:
        """The permanent id of the Group of the session at `session_address` whose invite is `invite`, while it is live
        or just after it ends, or None when no such session there has that invite."""
        ...

    async def refund(self, sign_in_mark: str) -> RefundOrDeleteAnswer:
        """Refunds all the unused bought Credits of the Account the Phone signed in with `sign_in_mark` is signed in to,
        unless it is hosting."""
        ...

    async def delete_account(self, sign_in_mark: str) -> RefundOrDeleteAnswer:
        """Deletes the Account the Phone signed in with `sign_in_mark` is signed in to, refunding its unused bought
        Credits, unless it is hosting."""
        ...


class AccountJobs(Protocol):
    """The jobs that answer the Phone page's asks of signing in, one per ask."""

    async def signed_in(self, mark: str) -> SignInState:
        """Whether a Phone sending `mark` is signed in, and as whom."""
        ...

    async def sign_in(self, google_id_token: str) -> SignInState:
        """Signs in the Phone sending `google_id_token`, if Google's sign-in button gave it that."""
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


# The header a Phone starting a session, asking how its start is going or ending it carries its mark in.
MARK_HEADER = "Start-Mark"

# How many random bytes a Phone makes a start's mark of, sent in base64: too many to guess.
MARK_BYTES = 32

# The header starting a session carries the permanent id of the Group it is for in.
GROUP_HEADER = "Group"

# The header making a Group carries its name in, as typed, percent-encoded as UTF-8 so any script travels.
GROUP_NAME_HEADER = "Group-Name"

# The header a signed-in Phone carries its sign-in mark in, starting a session or asking whether it is signed in.
SIGN_IN_HEADER = "Sign-In-Mark"

# The header signing in carries the ID token Google's sign-in button gave the Phone in.
GOOGLE_ID_TOKEN_HEADER = "Google-Id-Token"

# The headers becoming a Member carries the Session address of the session the Phone is in, and the invite that let it
# in, in: together they show the Phone is in that live session.
SESSION_ADDRESS_HEADER = "Session-Address"
INVITE_HEADER = "Invite"

# The header tapping Buy carries the place of the offer tapped in, among those SignedIn lists, such as 0.
BUY_OFFER_HEADER = "Buy-Offer"


async def _account(jobs: AccountJobs, headers: Mapping[str, str]) -> SignInState:
    return await jobs.signed_in(headers.get(SIGN_IN_HEADER, ""))


# Whether the Phone is signed in, asked as the Phone page opens.
ACCOUNT: Ask[AccountJobs, SignInState] = Ask("/account", _account)


async def _sign_in(jobs: AccountJobs, headers: Mapping[str, str]) -> SignInState:
    return await jobs.sign_in(headers.get(GOOGLE_ID_TOKEN_HEADER, ""))


# Signing in, with the ID token Google's sign-in button gave the Phone.
SIGN_IN: Ask[AccountJobs, SignInState] = Ask("/sign-in", _sign_in)


async def _sign_out(jobs: AccountJobs, headers: Mapping[str, str]) -> SignInState:
    return await jobs.sign_out(headers.get(SIGN_IN_HEADER, ""))


# Signing out.
SIGN_OUT: Ask[AccountJobs, SignInState] = Ask("/sign-out", _sign_out)


async def _groups(jobs: AccountJobs, headers: Mapping[str, str]) -> GroupsAnswer:
    return await jobs.groups(headers.get(SIGN_IN_HEADER, ""))


# The signed-in Phone's Groups, one of which Start is for.
GROUPS: Ask[AccountJobs, GroupsAnswer] = Ask("/groups", _groups)


async def _make_group(jobs: AccountJobs, headers: Mapping[str, str]) -> MakeGroupAnswer:
    return await jobs.make_group(headers.get(SIGN_IN_HEADER, ""), unquote(headers.get(GROUP_NAME_HEADER, "")))


# Making a Group at Start, with the name typed.
MAKE_GROUP: Ask[AccountJobs, MakeGroupAnswer] = Ask("/groups/new", _make_group)


async def _become_a_member(jobs: BothJobs, headers: Mapping[str, str]) -> BecomeAMemberAnswer:
    renting, accounts = jobs
    group = await renting.joinable_group(headers.get(SESSION_ADDRESS_HEADER, ""), headers.get(INVITE_HEADER, ""))
    if group is None:
        return MembershipRefused("Only someone in a session, or just after it ends, can join its Group.")
    return await accounts.become_a_member(headers.get(SIGN_IN_HEADER, ""), group)


# A Guest's Phone, signed in, making its Account a Member of the Group of the live session it is in.
BECOME_A_MEMBER: Ask[BothJobs, BecomeAMemberAnswer] = Ask("/groups/join", _become_a_member)


async def _buy(jobs: AccountJobs, headers: Mapping[str, str]) -> BuyAnswer:
    return await jobs.buy(headers.get(SIGN_IN_HEADER, ""), headers.get(BUY_OFFER_HEADER, ""))


# Tapping Buy for an amount: answered with the Stripe Checkout page the Phone pays on.
BUY: Ask[AccountJobs, BuyAnswer] = Ask("/buy", _buy)


async def _refund(jobs: FrontDeskJobs, headers: Mapping[str, str]) -> RefundOrDeleteAnswer:
    return await jobs.refund(headers.get(SIGN_IN_HEADER, ""))


# Tapping Refund: all the Account's unused bought Credits back to the cards they were paid with.
REFUND: Ask[FrontDeskJobs, RefundOrDeleteAnswer] = Ask("/refund", _refund)


async def _delete_account(jobs: FrontDeskJobs, headers: Mapping[str, str]) -> RefundOrDeleteAnswer:
    return await jobs.delete_account(headers.get(SIGN_IN_HEADER, ""))


# Deleting the Account: its unused bought Credits refunded, its Groups left, its money record kept as no one's.
DELETE_ACCOUNT: Ask[FrontDeskJobs, RefundOrDeleteAnswer] = Ask("/account/delete", _delete_account)


async def _start_session(jobs: FrontDeskJobs, headers: Mapping[str, str]) -> SessionStart:
    return await jobs.start_session(
        headers.get(SIGN_IN_HEADER, ""), headers.get(GROUP_HEADER, ""), headers.get(MARK_HEADER, "")
    )


# Starting a session for a Group, with a mark the Phone made: answered with the mark it keeps to follow the start.
START_SESSION: Ask[FrontDeskJobs, SessionStart] = Ask("/sessions", _start_session)


async def _start_progress(jobs: FrontDeskJobs, headers: Mapping[str, str]) -> StartProgress:
    return await jobs.start_progress(headers.get(MARK_HEADER, ""))


# How a start is going, asked with the Phone's mark, until it answers with the Phone's way in or that it won't come.
START_PROGRESS: Ask[FrontDeskJobs, StartProgress] = Ask("/sessions/progress", _start_progress)


async def _end_start(jobs: FrontDeskJobs, headers: Mapping[str, str]) -> EndStartAnswer:
    return await jobs.end_start(headers.get(MARK_HEADER, ""))


# The Host's end of the session, starting or live, asked with the Host mark: stops its GPU and its billing.
END_START: Ask[FrontDeskJobs, EndStartAnswer] = Ask("/sessions/end", _end_start)


async def _session_receipt(jobs: FrontDeskJobs, headers: Mapping[str, str]) -> ReceiptAnswer:
    return await jobs.session_receipt(headers.get(MARK_HEADER, ""))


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


def _is_a_mark(mark: str) -> bool:
    try:
        return len(b64decode(mark, validate=True)) == MARK_BYTES
    except ValueError:
        return False


def _anyone(request: Request) -> bool:
    # Each such ask answers only what its marks open.
    return True


def answering_at_the_front_desk(jobs: FrontDeskJobs, accounts: AccountJobs) -> list[BaseRoute]:
    """Every Phone page ask's route, each letting in only a Phone that may ask it. A start asked signed out is let in, to
    be told to sign in."""

    def may_start(request: Request) -> bool:
        mark = request.headers.get(SIGN_IN_HEADER, "")
        return accounts.account_of(mark) is None or (
            accounts.is_a_member(mark, request.headers.get(GROUP_HEADER, ""))
            and _is_a_mark(request.headers.get(MARK_HEADER, ""))
        )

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
