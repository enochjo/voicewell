from base64 import b64decode
from collections.abc import Awaitable, Callable
from dataclasses import Field, dataclass
from datetime import datetime
from typing import ClassVar, Literal, NewType, Protocol

from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route
from typing_extensions import TypeForm

from voicewell.hosting.groups import AccountId, Group, GroupId, VoiceInGroup
from voicewell.shared.desk_link import GuestKey, HostKey, SessionKey, VoiceId
from voicewell.shared.speech_models import SpeechModels
from voicewell.shared.wire import read_exactly, written

KEY_BYTES = 32
HOST_LINK_MARK = "host"

SignInMark = NewType("SignInMark", str)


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
class SignOut:
    sign_in: SignInMark


@dataclass(frozen=True)
class Member:
    group: GroupId
    account: AccountId
    name: str
    you: bool


@dataclass(frozen=True)
class Receipt:
    group: str
    started_at: datetime
    ended_at: datetime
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
    out_of_credits: bool
    speech_models: SpeechModels | None = None


@dataclass(frozen=True)
class BuyOffer:
    pays: str
    gets: str


@dataclass(frozen=True)
class Money:
    credits: str
    refundable: str | None
    refunded: str | None
    receipts: tuple[Receipt, ...]
    buy_offers: tuple[BuyOffer, ...]
    buy_terms: str


@dataclass(frozen=True)
class AccountShown:
    sign_in: SignInMark
    groups: tuple[Group, ...]
    members: tuple[Member, ...] | None
    voices: tuple[VoiceInGroup, ...]
    money: Money | None
    sound_goes: str


@dataclass(frozen=True)
class ByGoogle:
    client_id: str


@dataclass(frozen=True)
class ByHostLink:
    pass


@dataclass(frozen=True)
class SignedOut:
    signs_in: ByGoogle | ByHostLink


@dataclass(frozen=True)
class MakeGroup(BySomeoneSignedIn):
    name: str


@dataclass(frozen=True)
class GroupMade:
    group: Group


@dataclass(frozen=True)
class DeleteVoice(BySomeoneSignedIn):
    group: GroupId
    voice: VoiceId


@dataclass(frozen=True)
class SeeSpeechModels(BySomeoneSignedIn):
    pass


@dataclass(frozen=True)
class PricedSpeechModels:
    speech_models: SpeechModels
    hourly_price: str | None


@dataclass(frozen=True)
class SpeechModelsOffered:
    usual: SpeechModels
    highest_hourly_price: str
    pairs: tuple[PricedSpeechModels, ...]


@dataclass(frozen=True)
class SpeechModelsNotOffered:
    pass


@dataclass(frozen=True)
class StartSession(BySomeoneSignedIn):
    group: GroupId
    host_key: HostKey
    speech_models: SpeechModels | None


@dataclass(frozen=True)
class Hosting:
    host_key: HostKey
    guest_key: GuestKey
    group_name: str
    sound_goes: str
    costs_credits: bool


@dataclass(frozen=True)
class Visiting:
    guest_key: GuestKey
    group_name: str
    sound_goes: str


type YourSession = Hosting | Visiting


@dataclass(frozen=True)
class AllRoomsBusy:
    why: str


@dataclass(frozen=True)
class NotAMember:
    pass


@dataclass(frozen=True)
class FollowStart:
    key: SessionKey


type StartStage = Literal["renting", "setting_up"]


@dataclass(frozen=True)
class OnItsWay:
    session: YourSession
    stage: StartStage
    elapsed_seconds: int
    expected_seconds: int


@dataclass(frozen=True)
class Ready:
    session: YourSession
    address: str


@dataclass(frozen=True)
class StartFailed:
    why: str


@dataclass(frozen=True)
class SessionOver:
    was_live: bool


@dataclass(frozen=True)
class EndOrCancel:
    host_key: HostKey


@dataclass(frozen=True)
class BillingStopped:
    pass


class Record(Protocol):
    __dataclass_fields__: ClassVar[dict[str, Field[object]]]


@dataclass(frozen=True)
class Ask[Asked: Record, Answer: Record]:
    path: str
    asked: type[Asked]
    answers: TypeForm[Answer]


SEE_ACCOUNT = Ask("/account", SeeAccount, AccountShown | SignedOut)
SIGN_OUT = Ask("/sign-out", SignOut, SignedOut)
MAKE_GROUP = Ask("/groups/new", MakeGroup, GroupMade | SignedOut)
DELETE_VOICE = Ask("/voices/delete", DeleteVoice, AccountShown | SignedOut)
SEE_SPEECH_MODELS = Ask("/speech-models", SeeSpeechModels, SpeechModelsOffered | SpeechModelsNotOffered | SignedOut)
START_SESSION = Ask("/sessions", StartSession, YourSession | AllRoomsBusy | NotAMember | SignedOut)
FOLLOW_START = Ask("/sessions/progress", FollowStart, OnItsWay | Ready | StartFailed | SessionOver)
END_OR_CANCEL = Ask("/sessions/end", EndOrCancel, BillingStopped)


def answered[Asked: Record, Answer: Record](
    ask: Ask[Asked, Answer], job: Callable[[Asked], Awaitable[Answer | None]]
) -> Route:

    async def answers(request: Request) -> Response:
        return await answer(request, ask, job)

    return Route(ask.path, answers, methods=["POST"])


async def answer[Asked: Record, Answer: Record](
    request: Request, ask: Ask[Asked, Answer], job: Callable[[Asked], Awaitable[Answer | None]]
) -> Response:
    asked = read_exactly((await request.body()).decode(errors="replace"), ask.asked)
    said = None if asked is None else await job(asked)
    if said is None:
        return Response(status_code=400)
    return Response(written(said), media_type="application/json")
