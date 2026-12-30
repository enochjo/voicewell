from base64 import b64decode
from collections.abc import Sequence
from dataclasses import Field, dataclass
from typing import ClassVar, Protocol

from typing_extensions import TypeForm

from voicewell.front_desk.accounts import SignInMark
from voicewell.front_desk.credits import BuyOffer, Receipt
from voicewell.front_desk.database import AccountId
from voicewell.front_desk.groups import Group, GroupId, VoiceInGroup
from voicewell.front_desk.sessions import (
    AllRoomsBusy,
    OnItsWay,
    Ready,
    SessionOver,
    SpeechModelsOffered,
    StartFailed,
    YourSession,
)
from voicewell.shared.desk_link import GuestKey, HostKey, SessionKey, VoiceId
from voicewell.shared.speech_models import SpeechModels

KEY_BYTES = 32


def is_a_key(key: str) -> bool:
    try:
        return len(b64decode(key, validate=True)) == KEY_BYTES
    except ValueError:
        return False


@dataclass(frozen=True)
class BySomeoneSignedIn:
    sign_in: SignInMark


@dataclass(frozen=True)
class SeeAccount:
    sign_in: SignInMark | None


@dataclass(frozen=True)
class SignIn:
    google_id_token: str


@dataclass(frozen=True)
class SignOut:
    sign_in: SignInMark


@dataclass(frozen=True)
class Member:
    group: GroupId
    account: AccountId
    name: str
    you: bool


@dataclass(frozen=True)
class AccountShown:
    sign_in: SignInMark
    groups: tuple[Group, ...]
    members: tuple[Member, ...]
    voices: tuple[VoiceInGroup, ...]
    credits: str
    refundable: str | None
    refunded: str | None
    receipts: tuple[Receipt, ...]
    buy_offers: tuple[BuyOffer, ...]
    buy_terms: str


@dataclass(frozen=True)
class SignedOut:
    google_client_id: str


@dataclass(frozen=True)
class MakeGroup(BySomeoneSignedIn):
    name: str


@dataclass(frozen=True)
class GroupMade:
    group: Group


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
class DeleteVoice(BySomeoneSignedIn):
    group: GroupId
    voice: VoiceId


@dataclass(frozen=True)
class RemoveMember(BySomeoneSignedIn):
    group: GroupId
    account: AccountId
    group_may_go: bool


@dataclass(frozen=True)
class Buy(BySomeoneSignedIn):
    offer: int


@dataclass(frozen=True)
class CheckoutOpened:
    address: str


@dataclass(frozen=True)
class Refund(BySomeoneSignedIn):
    pass


@dataclass(frozen=True)
class DeleteAccount(BySomeoneSignedIn):
    pass


@dataclass(frozen=True)
class EndSessionFirst:
    pass


@dataclass(frozen=True)
class SeeSpeechModels(BySomeoneSignedIn):
    pass


@dataclass(frozen=True)
class SpeechModelsNotOffered:
    pass


@dataclass(frozen=True)
class StartSession(BySomeoneSignedIn):
    group: GroupId
    host_key: HostKey
    speech_models: SpeechModels | None


@dataclass(frozen=True)
class NotAMember:
    pass


@dataclass(frozen=True)
class FollowStart:
    key: SessionKey


@dataclass(frozen=True)
class EndOrCancel:
    host_key: HostKey


@dataclass(frozen=True)
class BillingStopped:
    pass


@dataclass(frozen=True)
class SeeReceipt:
    host_key: HostKey


@dataclass(frozen=True)
class NoReceiptYet:
    pass


class Record(Protocol):
    __dataclass_fields__: ClassVar[dict[str, Field[object]]]


@dataclass(frozen=True)
class Ask[Asked: Record, Answer: Record]:
    path: str
    asked: type[Asked]
    answers: TypeForm[Answer]


SEE_ACCOUNT = Ask("/account", SeeAccount, AccountShown | SignedOut)
SIGN_IN = Ask("/sign-in", SignIn, AccountShown | SignedOut)
SIGN_OUT = Ask("/sign-out", SignOut, SignedOut)
MAKE_GROUP = Ask("/groups/new", MakeGroup, GroupMade | SignedOut)
BECOME_A_MEMBER = Ask("/groups/join", BecomeAMember, BecameAMember | MembershipRefused | SignedOut)
SAY_WHOSE_VOICE = Ask("/voices/whose", SayWhoseVoice, AccountShown | SignedOut)
DELETE_VOICE = Ask("/voices/delete", DeleteVoice, AccountShown | SignedOut)
REMOVE_MEMBER = Ask("/groups/remove", RemoveMember, AccountShown | SignedOut)
BUY = Ask("/buy", Buy, CheckoutOpened | SignedOut)
REFUND = Ask("/refund", Refund, AccountShown | EndSessionFirst | SignedOut)
DELETE_ACCOUNT = Ask("/account/delete", DeleteAccount, EndSessionFirst | SignedOut)
SEE_SPEECH_MODELS = Ask("/speech-models", SeeSpeechModels, SpeechModelsOffered | SpeechModelsNotOffered | SignedOut)
START_SESSION = Ask("/sessions", StartSession, YourSession | AllRoomsBusy | NotAMember | SignedOut)
FOLLOW_START = Ask("/sessions/progress", FollowStart, OnItsWay | Ready | StartFailed | SessionOver)
END_OR_CANCEL = Ask("/sessions/end", EndOrCancel, BillingStopped)
SEE_RECEIPT = Ask("/sessions/receipt", SeeReceipt, Receipt | NoReceiptYet)

ASKS: Sequence[Ask[Record, Record]] = tuple(named for named in [*globals().values()] if isinstance(named, Ask))
