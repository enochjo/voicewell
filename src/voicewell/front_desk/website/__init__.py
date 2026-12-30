from collections.abc import Awaitable, Callable

from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from voicewell.front_desk.accounts import Account, Accounts, SignInMark
from voicewell.front_desk.credits import Credits, Receipt, Statement
from voicewell.front_desk.database import Database
from voicewell.front_desk.groups import Groups
from voicewell.front_desk.sessions import (
    AllRoomsBusy,
    OnItsWay,
    Ready,
    SessionOver,
    Sessions,
    SpeechModelsOffered,
    StartFailed,
    YourSession,
)
from voicewell.front_desk.website.asks import (
    BECOME_A_MEMBER,
    BUY,
    DELETE_ACCOUNT,
    DELETE_VOICE,
    END_OR_CANCEL,
    FOLLOW_START,
    MAKE_GROUP,
    REFUND,
    REMOVE_MEMBER,
    SAY_WHOSE_VOICE,
    SEE_ACCOUNT,
    SEE_RECEIPT,
    SEE_SPEECH_MODELS,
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
    DeleteVoice,
    EndOrCancel,
    EndSessionFirst,
    FollowStart,
    GroupMade,
    MakeGroup,
    Member,
    MembershipRefused,
    NoReceiptYet,
    NotAMember,
    Record,
    Refund,
    RemoveMember,
    SayWhoseVoice,
    SeeAccount,
    SeeReceipt,
    SeeSpeechModels,
    SignedOut,
    SignIn,
    SignOut,
    StartSession,
    is_a_key,
)
from voicewell.shared.speech_models import SpeechModels
from voicewell.shared.wire import read_exactly, written


class Website:
    def __init__(
        self, database: Database, accounts: Accounts, groups: Groups, *, hosts_credits: Credits, sessions: Sessions
    ) -> None:
        self._database = database
        self._accounts = accounts
        self._groups = groups
        self._credits = hosts_credits
        self._sessions = sessions

    @property
    def routes(self) -> list[Route]:
        return [
            _answered(SEE_ACCOUNT, self._see_account),
            _answered(SIGN_IN, self._sign_in),
            _answered(SIGN_OUT, self._sign_out),
            self._answered_signed_in(MAKE_GROUP, self._make_group),
            self._answered_signed_in(BECOME_A_MEMBER, self._become_a_member),
            self._answered_signed_in(SAY_WHOSE_VOICE, self._say_whose_voice),
            self._answered_signed_in(DELETE_VOICE, self._delete_voice),
            self._answered_signed_in(REMOVE_MEMBER, self._remove_member),
            self._answered_signed_in(BUY, self._buy),
            self._answered_signed_in(REFUND, self._refund),
            self._answered_signed_in(DELETE_ACCOUNT, self._delete_account),
            self._answered_signed_in(SEE_SPEECH_MODELS, self._see_speech_models),
            self._answered_signed_in(START_SESSION, self._start_session),
            _answered(FOLLOW_START, self._follow_start),
            _answered(END_OR_CANCEL, self._end_or_cancel),
            _answered(SEE_RECEIPT, self._see_receipt),
        ]

    def _answered_signed_in[Asked: BySomeoneSignedIn, Answer: Record](
        self, ask: Ask[Asked, Answer | SignedOut], job: Callable[[Asked, Account], Awaitable[Answer | SignedOut | None]]
    ) -> Route:
        async def by_account(asked: Asked) -> Answer | SignedOut | None:
            answer = self._by_account(asked.sign_in, lambda account: job(asked, account))
            return answer if isinstance(answer, SignedOut) else await answer

        return _answered(ask, by_account)

    def _by_account[Answer](self, sign_in: SignInMark, job: Callable[[Account], Answer]) -> Answer | SignedOut:
        account = self._accounts.signed_in(sign_in)
        return self._signed_out() if account is None else job(account)

    async def _see_account(self, asked: SeeAccount) -> AccountShown | SignedOut:
        sign_in = asked.sign_in
        if sign_in is None:
            return self._signed_out()

        return self._by_account(sign_in, lambda account: self._shown(sign_in, account))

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
            return MembershipRefused("A Group can be joined only while its session is live.")
        group = self._groups.join(account.id, open_to.id)
        return MembershipRefused("This Group no longer exists.") if group is None else BecameAMember(group)

    async def _say_whose_voice(self, asked: SayWhoseVoice, account: Account) -> AccountShown:
        if asked.mine:
            self._groups.claim_voice(asked.group, asked.voice, by=account.id)
        else:
            self._groups.disclaim_voice(asked.group, asked.voice, by=account.id)
        return self._shown(asked.sign_in, account)

    async def _delete_voice(self, asked: DeleteVoice, account: Account) -> AccountShown:
        self._groups.delete_voice(asked.group, asked.voice, by=account.id)
        return self._shown(asked.sign_in, account)

    async def _remove_member(self, asked: RemoveMember, account: Account) -> AccountShown:
        self._groups.remove(asked.group, asked.account, by=account.id, group_may_go=asked.group_may_go)
        return self._shown(asked.sign_in, account)

    async def _buy(self, asked: Buy, account: Account) -> CheckoutOpened | None:
        if not self._may_buy(account, self._credits.statement(account.id)):
            return None
        address = await self._credits.buy(account.id, asked.offer)
        return None if address is None else CheckoutOpened(address)

    async def _refund(self, asked: Refund, account: Account) -> AccountShown | EndSessionFirst:
        return self._shown(asked.sign_in, account) if self._credits.refund(account.id) else EndSessionFirst()

    async def _delete_account(self, _asked: DeleteAccount, account: Account) -> EndSessionFirst | SignedOut:
        with self._database.changing():
            if not self._credits.close(account.id):
                return EndSessionFirst()
            self._groups.leave(account.id)
            self._accounts.delete(account.id)
        return self._signed_out()

    async def _see_speech_models(self, _asked: SeeSpeechModels, _account: Account) -> SpeechModelsOffered:
        return await self._sessions.speech_models_offered()

    async def _start_session(
        self, asked: StartSession, account: Account
    ) -> YourSession | AllRoomsBusy | NotAMember | None:
        if not is_a_key(asked.host_key):
            return None
        group = next((group for group in self._groups.of(account.id) if group.id == asked.group), None)
        if group is None:
            return NotAMember()
        speech_models = asked.speech_models or SpeechModels()
        return self._sessions.start(account.id, group, asked.host_key, speech_models=speech_models)

    async def _follow_start(self, asked: FollowStart) -> OnItsWay | Ready | StartFailed | SessionOver:
        return self._sessions.progress(asked.key)

    async def _end_or_cancel(self, asked: EndOrCancel) -> BillingStopped:
        self._sessions.end(asked.host_key)
        return BillingStopped()

    async def _see_receipt(self, asked: SeeReceipt) -> Receipt | NoReceiptYet:
        return self._sessions.receipt(asked.host_key) or NoReceiptYet()

    def _signed_out(self) -> SignedOut:
        return SignedOut(self._accounts.google_client_id)

    def _shown(self, sign_in: SignInMark, account: Account) -> AccountShown:
        money = self._credits.statement(account.id)
        groups = self._groups.of(account.id)
        names = {each.id: each.name for each in self._accounts.every()}
        return AccountShown(
            sign_in,
            groups,
            tuple(
                Member(group.id, member, names[member], you=member == account.id)
                for group in groups
                for member in self._groups.members(group.id)
            ),
            self._groups.voices_known_to(account.id),
            money.credits,
            money.refundable,
            money.refunded,
            money.receipts,
            money.buy_offers if self._may_buy(account, money) else (),
            money.buy_terms,
        )

    def _may_buy(self, account: Account, money: Statement) -> bool:
        return money.real_money or self._accounts.is_the_owners(account)


def _answered[Asked: Record, Answer: Record](
    ask: Ask[Asked, Answer], job: Callable[[Asked], Awaitable[Answer | None]]
) -> Route:

    async def answered(request: Request) -> Response:
        asked = read_exactly((await request.body()).decode(errors="replace"), ask.asked)
        answer = None if asked is None else await job(asked)
        if answer is None:
            return Response(status_code=400)
        return Response(written(answer), media_type="application/json")

    return Route(ask.path, answered, methods=["POST"])
