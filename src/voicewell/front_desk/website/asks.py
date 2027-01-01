from collections.abc import Sequence
from dataclasses import dataclass

from voicewell.hosting import page_asks
from voicewell.hosting.groups import AccountId, Group, GroupId
from voicewell.hosting.page_asks import AccountShown, Ask, BySomeoneSignedIn, Receipt, Record, SignedOut
from voicewell.shared.desk_link import GuestKey, HostKey, VoiceId


@dataclass(frozen=True)
class SignIn:
    google_id_token: str


@dataclass(frozen=True)
class BecomeAMember(BySomeoneSignedIn):
    guest_key: GuestKey


@dataclass(frozen=True)
class BecameAMember:
    group: Group


@dataclass(frozen=True)
class MembershipRefused:
    why: str


@dataclass(frozen=True)
class SayWhoseVoice(BySomeoneSignedIn):
    group: GroupId
    voice: VoiceId
    mine: bool


@dataclass(frozen=True)
class RemoveMember(BySomeoneSignedIn):
    group: GroupId
    account: AccountId
    group_may_go: bool


@dataclass(frozen=True)
class Buy(BySomeoneSignedIn):
    offer: str


@dataclass(frozen=True)
class Refund(BySomeoneSignedIn):
    amount: str


@dataclass(frozen=True)
class RefundableChanged:
    account: AccountShown


@dataclass(frozen=True)
class DeleteAccount(BySomeoneSignedIn):
    refundable: str | None


@dataclass(frozen=True)
class EndSessionFirst:
    pass


@dataclass(frozen=True)
class SeeReceipt:
    host_key: HostKey


@dataclass(frozen=True)
class NoReceiptYet:
    pass


SIGN_IN = Ask("/sign-in", SignIn, AccountShown | SignedOut)
BECOME_A_MEMBER = Ask("/groups/join", BecomeAMember, BecameAMember | MembershipRefused | SignedOut)
SAY_WHOSE_VOICE = Ask("/voices/whose", SayWhoseVoice, AccountShown | SignedOut)
REMOVE_MEMBER = Ask("/groups/remove", RemoveMember, AccountShown | SignedOut)
REFUND = Ask("/refund", Refund, AccountShown | RefundableChanged | EndSessionFirst | SignedOut)
DELETE_ACCOUNT = Ask("/account/delete", DeleteAccount, RefundableChanged | EndSessionFirst | SignedOut)
SEE_RECEIPT = Ask("/sessions/receipt", SeeReceipt, Receipt | NoReceiptYet)

BUY_PATH = "/buy"
PAID = "/buying/#paid"
NOT_PAID = "/buying/#not-paid"
SIGNED_OUT = "/buying/#signed-out"
NOT_FOR_SALE = "/buying/#not-for-sale"
STRIPE_UNREACHED = "/buying/#stripe-unreached"

ASKS: Sequence[Ask[Record, Record]] = tuple(
    named for named in [*vars(page_asks).values(), *globals().values()] if isinstance(named, Ask)
)
