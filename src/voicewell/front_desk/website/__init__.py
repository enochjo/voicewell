from collections.abc import Awaitable, Callable
from http import HTTPStatus
from urllib.parse import parse_qsl

from starlette.requests import Request
from starlette.responses import RedirectResponse, Response
from starlette.routing import Route

from voicewell.front_desk.accounts import Account, Accounts
from voicewell.front_desk.credits import Credits, RefundRefused, Statement
from voicewell.front_desk.sessions import Sessions
from voicewell.front_desk.website.asks import (
    BECOME_A_MEMBER,
    BUY_PATH,
    DELETE_ACCOUNT,
    NOT_FOR_SALE,
    REFUND,
    REMOVE_MEMBER,
    SAY_WHOSE_VOICE,
    SEE_RECEIPT,
    SIGN_IN,
    SIGNED_OUT,
    STRIPE_UNREACHED,
    BecameAMember,
    BecomeAMember,
    Buy,
    DeleteAccount,
    EndSessionFirst,
    MembershipRefused,
    NoReceiptYet,
    Refund,
    RefundableChanged,
    RemoveMember,
    SayWhoseVoice,
    SeeReceipt,
    SignIn,
)
from voicewell.hosting.database import Database
from voicewell.hosting.groups import Groups
from voicewell.hosting.letting_in import start_for
from voicewell.hosting.page_asks import (
    DELETE_VOICE,
    END_OR_CANCEL,
    FOLLOW_START,
    MAKE_GROUP,
    SEE_ACCOUNT,
    SEE_SPEECH_MODELS,
    SIGN_OUT,
    START_SESSION,
    AccountShown,
    AllRoomsBusy,
    Ask,
    BillingStopped,
    BuyOffer,
    ByGoogle,
    BySomeoneSignedIn,
    DeleteVoice,
    EndOrCancel,
    FollowStart,
    GroupMade,
    MakeGroup,
    Member,
    Money,
    NotAMember,
    OnItsWay,
    Ready,
    Receipt,
    Record,
    SeeAccount,
    SeeSpeechModels,
    SessionOver,
    SignedOut,
    SignInMark,
    SignOut,
    SpeechModelsOffered,
    StartFailed,
    StartSession,
    YourSession,
    answered,
)
from voicewell.shared.speech_models import SpeechModels
from voicewell.shared.tasks import tried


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
            answered(SEE_ACCOUNT, self._see_account),
            answered(SIGN_IN, self._sign_in),
            answered(SIGN_OUT, self._sign_out),
            self._answered_signed_in(MAKE_GROUP, self._make_group),
            self._answered_signed_in(BECOME_A_MEMBER, self._become_a_member),
            self._answered_signed_in(SAY_WHOSE_VOICE, self._say_whose_voice),
            self._answered_signed_in(DELETE_VOICE, self._delete_voice),
            self._answered_signed_in(REMOVE_MEMBER, self._remove_member),
            Route(BUY_PATH, self._buy, methods=["POST"]),
            self._answered_signed_in(REFUND, self._refund),
            self._answered_signed_in(DELETE_ACCOUNT, self._delete_account),
            self._answered_signed_in(SEE_SPEECH_MODELS, self._see_speech_models),
            self._answered_signed_in(START_SESSION, self._start_session),
            answered(FOLLOW_START, self._follow_start),
            answered(END_OR_CANCEL, self._end_or_cancel),
            answered(SEE_RECEIPT, self._see_receipt),
        ]

    def _answered_signed_in[Asked: BySomeoneSignedIn, Answer: Record](
        self, ask: Ask[Asked, Answer | SignedOut], job: Callable[[Asked, Account], Awaitable[Answer | SignedOut | None]]
    ) -> Route:
        async def by_account(asked: Asked) -> Answer | SignedOut | None:
            answer = self._by_account(asked.sign_in, lambda account: job(asked, account))
            return answer if isinstance(answer, SignedOut) else await answer

        return answered(ask, by_account)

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

    async def _buy(self, request: Request) -> Response:
        sent = dict(parse_qsl((await request.body()).decode(errors="replace")))
        leads_to = await self._checkout(Buy(SignInMark(sent.get("sign_in", "")), sent.get("offer", "")))
        return RedirectResponse(leads_to, status_code=HTTPStatus.SEE_OTHER)

    async def _checkout(self, asked: Buy) -> str:
        account = self._accounts.signed_in(asked.sign_in)
        if account is None:
            return SIGNED_OUT
        offers = {str(offer) for offer, _ in enumerate(self._offered(account, self._credits.statement(account.id)))}
        if asked.offer not in offers:
            return NOT_FOR_SALE
        opened = self._credits.buy(account.id, int(asked.offer))
        return await tried(opened, if_it_fails="Stripe opened no checkout") or STRIPE_UNREACHED

    async def _refund(self, asked: Refund, account: Account) -> AccountShown | RefundableChanged | EndSessionFirst:
        outcome = self._credits.refund(account.id, asked.amount)
        if outcome != "done":
            return self._refund_refused(outcome, asked.sign_in, account)
        return self._shown(asked.sign_in, account)

    async def _delete_account(
        self, asked: DeleteAccount, account: Account
    ) -> RefundableChanged | EndSessionFirst | SignedOut:
        with self._database.changing():
            outcome = self._credits.close(account.id, asked.refundable)
            if outcome != "done":
                return self._refund_refused(outcome, asked.sign_in, account)
            self._groups.leave(account.id)
            self._accounts.delete(account.id)
            return self._signed_out()

    def _refund_refused(
        self, why: RefundRefused, mark: SignInMark, account: Account
    ) -> RefundableChanged | EndSessionFirst:
        match why:
            case "still_hosting":
                return EndSessionFirst()
            case "refundable_changed":
                return RefundableChanged(self._shown(mark, account))

    async def _see_speech_models(self, _asked: SeeSpeechModels, _account: Account) -> SpeechModelsOffered:
        return await self._sessions.speech_models_offered()

    async def _start_session(
        self, asked: StartSession, account: Account
    ) -> YourSession | AllRoomsBusy | NotAMember | None:
        speech_models = asked.speech_models or SpeechModels()
        return start_for(
            asked,
            self._groups,
            lambda group: self._sessions.start(account.id, group, asked.host_key, speech_models=speech_models),
            host=account.id,
        )

    async def _follow_start(self, asked: FollowStart) -> OnItsWay | Ready | StartFailed | SessionOver:
        return self._sessions.progress(asked.key)

    async def _end_or_cancel(self, asked: EndOrCancel) -> BillingStopped:
        self._sessions.end(asked.host_key)
        return BillingStopped()

    async def _see_receipt(self, asked: SeeReceipt) -> Receipt | NoReceiptYet:
        return self._sessions.receipt(asked.host_key) or NoReceiptYet()

    def _signed_out(self) -> SignedOut:
        return SignedOut(ByGoogle(self._accounts.google_client_id))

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
            Money(
                money.credits,
                money.refundable,
                money.refunded,
                money.refund_days,
                money.receipts,
                self._offered(account, money),
                money.buy_terms,
            ),
        )

    def _offered(self, account: Account, money: Statement) -> tuple[BuyOffer, ...]:
        return money.buy_offers if money.real_money or self._accounts.is_the_owners(account) else ()
