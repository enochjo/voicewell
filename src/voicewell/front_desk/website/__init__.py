"""The website: answers every ask a Phone page makes, having found out once who asks, and serves the page itself."""

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import TYPE_CHECKING

from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import BaseRoute, Mount, Route
from starlette.staticfiles import StaticFiles

from voicewell.front_desk.accounts import Account, Accounts
from voicewell.front_desk.credits import Credits, Statement
from voicewell.front_desk.credits.tabs import Receipt
from voicewell.front_desk.database import Database
from voicewell.front_desk.groups import Groups
from voicewell.front_desk.sessions import (
    AllRoomsBusy,
    OnItsWay,
    Ready,
    SessionOver,
    Sessions,
    StartFailed,
    YourSession,
)
from voicewell.front_desk.website.asks import (
    BECOME_A_MEMBER,
    BUY,
    DELETE_ACCOUNT,
    END_OR_CANCEL,
    FOLLOW_START,
    MAKE_GROUP,
    REFUND,
    SEE_ACCOUNT,
    SEE_RECEIPT,
    SIGN_IN,
    SIGN_OUT,
    START_SESSION,
    AccountShown,
    Ask,
    BecameAMember,
    BecomeAMember,
    BillingStopped,
    Buy,
    BySomeoneSignedIn,
    CheckoutOpened,
    DeleteAccount,
    EndOrCancel,
    EndSessionFirst,
    FollowStart,
    GroupMade,
    MakeGroup,
    MembershipRefused,
    NoReceiptYet,
    Refund,
    SeeAccount,
    SeeReceipt,
    SignedOut,
    SignIn,
    SignOut,
    StartSession,
    is_a_key,
)
from voicewell.shared.wire import read_exactly, written

if TYPE_CHECKING:
    from _typeshed import DataclassInstance


class Website:
    """The page built into the folder `page`, and the answer to each ask on the list in `asks`. Its owner is whoever signs in
    with `owner_email`. The jobs below answer None for what no page of ours would ask."""

    def __init__(
        self,
        database: Database,
        accounts: Accounts,
        groups: Groups,
        credits: Credits,
        sessions: Sessions,
        owner_email: str,
        page: Path,
    ) -> None:
        self._database = database
        self._accounts = accounts
        self._groups = groups
        self._credits = credits
        self._sessions = sessions
        self._owner_email = owner_email
        self._page = page

    @property
    def routes(self) -> list[BaseRoute]:
        """Where the website answers. The page's comes last, as it takes every path left."""
        return [
            _answered(SEE_ACCOUNT, self._see_account),
            _answered(SIGN_IN, self._sign_in),
            _answered(SIGN_OUT, self._sign_out),
            self._answered_signed_in(MAKE_GROUP, self._make_group),
            self._answered_signed_in(BECOME_A_MEMBER, self._become_a_member),
            self._answered_signed_in(BUY, self._buy),
            self._answered_signed_in(REFUND, self._refund),
            self._answered_signed_in(DELETE_ACCOUNT, self._delete_account),
            self._answered_signed_in(START_SESSION, self._start_session),
            _answered(FOLLOW_START, self._follow_start),
            _answered(END_OR_CANCEL, self._end_or_cancel),
            _answered(SEE_RECEIPT, self._see_receipt),
            Mount("/", StaticFiles(directory=self._page, html=True)),
        ]

    def _answered_signed_in[Asked: BySomeoneSignedIn, Answer: DataclassInstance](
        self, ask: Ask[Asked, Answer | SignedOut], job: Callable[[Asked, Account], Awaitable[Answer | SignedOut | None]]
    ) -> Route:
        async def by_account(asked: Asked) -> Answer | SignedOut | None:
            account = self._accounts.signed_in(asked.sign_in)
            return self._signed_out() if account is None else await job(asked, account)

        return _answered(ask, by_account)

    async def _see_account(self, asked: SeeAccount) -> AccountShown | SignedOut:
        account = None if asked.sign_in is None else self._accounts.signed_in(asked.sign_in)
        return self._signed_out() if account is None or asked.sign_in is None else self._shown(asked.sign_in, account)

    async def _sign_in(self, asked: SignIn) -> AccountShown | SignedOut:
        return await self._see_account(SeeAccount(await self._accounts.sign_in(asked.google_id_token)))

    async def _sign_out(self, asked: SignOut) -> SignedOut:
        self._accounts.sign_out(asked.sign_in)
        return self._signed_out()

    async def _make_group(self, asked: MakeGroup, account: Account) -> GroupMade:
        return GroupMade(self._groups.make(account.id, asked.name))

    async def _become_a_member(self, asked: BecomeAMember, account: Account) -> BecameAMember | MembershipRefused:
        open_to = self._sessions.group_open_to(asked.guest_key)
        if open_to is None:
            return MembershipRefused("Only someone in a session, or just after it ends, can join its Group.")
        group = self._groups.join(account.id, open_to.id)
        return MembershipRefused("This Group no longer exists.") if group is None else BecameAMember(group)

    async def _buy(self, asked: Buy, account: Account) -> CheckoutOpened | None:
        if not self._may_buy(account, self._credits.statement(account.id)):
            return None
        address = await self._credits.buy(account.id, asked.offer)
        return None if address is None else CheckoutOpened(address)

    async def _refund(self, asked: Refund, account: Account) -> AccountShown | EndSessionFirst:
        return self._shown(asked.sign_in, account) if self._credits.refund(account.id) else EndSessionFirst()

    async def _delete_account(self, asked: DeleteAccount, account: Account) -> EndSessionFirst | SignedOut:
        with self._database.changing():
            if not self._credits.close(account.id):
                return EndSessionFirst()
            self._groups.leave(account.id)
            self._accounts.delete(account.id)
        return self._signed_out()

    async def _start_session(self, asked: StartSession, account: Account) -> YourSession | AllRoomsBusy | None:
        group = next((group for group in self._groups.of(account.id) if group.id == asked.group), None)
        if group is None or not is_a_key(asked.host_key):
            return None
        return self._sessions.start(account.id, group, asked.host_key)

    async def _follow_start(self, asked: FollowStart) -> OnItsWay | Ready | StartFailed | SessionOver:
        return self._sessions.progress(asked.key)

    async def _end_or_cancel(self, asked: EndOrCancel) -> BillingStopped:
        self._sessions.end(asked.host_key)
        return BillingStopped()

    async def _see_receipt(self, asked: SeeReceipt) -> Receipt | NoReceiptYet:
        return self._sessions.receipt(asked.host_key) or NoReceiptYet()

    def _signed_out(self) -> SignedOut:
        return SignedOut(self._accounts.google_client_id)

    def _shown(self, sign_in: str, account: Account) -> AccountShown:
        money = self._credits.statement(account.id)
        return AccountShown(
            sign_in,
            self._groups.of(account.id),
            money.credits,
            money.refundable,
            money.refunded,
            money.receipts,
            money.buy_offers if self._may_buy(account, money) else (),
            money.buy_terms,
        )

    def _may_buy(self, account: Account, money: Statement) -> bool:
        # While Stripe takes test cards, a stranger buying could run real GPUs on fake money.
        return money.real_money or account.email == self._owner_email


def _answered[Asked, Answer: DataclassInstance](
    ask: Ask[Asked, Answer], job: Callable[[Asked], Awaitable[Answer | None]]
) -> Route:
    """The route where `job` answers `ask`."""

    async def answered(request: Request) -> Response:
        asked = read_exactly((await request.body()).decode(errors="replace"), ask.asked)
        answer = None if asked is None else await job(asked)
        if answer is None:
            return Response(status_code=400)
        return Response(written(answer), media_type="application/json")

    return Route(ask.path, answered, methods=["POST"])
