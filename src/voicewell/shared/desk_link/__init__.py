import asyncio
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import NewType, Protocol

from voicewell.shared.clock import Clock
from voicewell.shared.tasks import first_done

__all__ = [
    "CODE_PATH",
    "HAIKU",
    "SESSION_PORT",
    "EnrolledVoice",
    "ForgetVoice",
    "FrontDesk",
    "GuestKey",
    "HaikuUse",
    "HostKey",
    "KeepVoice",
    "KeptVoice",
    "Orders",
    "SessionNow",
    "SessionOrder",
    "VoiceChange",
    "VoiceForgotten",
    "VoiceId",
    "keep_calling_in",
    "secret_header",
    "what_stands",
]

SESSION_PORT = 8080

_CALLS_EVERY_SECONDS = 10
_TELLS_ITS_END_EVERY_SECONDS = 2


HostKey = NewType("HostKey", str)
GuestKey = NewType("GuestKey", str)
VoiceId = NewType("VoiceId", str)


@dataclass(frozen=True)
class SessionOrder:
    session_secret: str
    front_desk_address: str
    host_key: HostKey
    guest_key: GuestKey
    end_by: datetime
    anthropic_api_key: str


HAIKU = "claude-haiku-5-5"


@dataclass(frozen=True)
class HaikuUse:
    model: str
    input_tokens: int
    output_tokens: int

    def and_more(self, input_tokens: int, *, output_tokens: int) -> "HaikuUse":
        return HaikuUse(self.model, self.input_tokens + input_tokens, self.output_tokens + output_tokens)


@dataclass(frozen=True)
class SessionNow:
    haiku: HaikuUse
    ended_ago: timedelta | None


@dataclass(frozen=True)
class Orders:
    credits_low: bool
    end: bool


@dataclass(frozen=True)
class EnrolledVoice:
    id: VoiceId
    name: str
    voiceprint: tuple[float, ...]


@dataclass(frozen=True)
class VoiceForgotten:
    pass


class FrontDesk(Protocol):
    async def call_in(self, now: SessionNow) -> Orders | None: ...

    async def voices(self) -> tuple[EnrolledVoice, ...] | None: ...

    async def keep_voice(self, voice: EnrolledVoice) -> EnrolledVoice | VoiceForgotten | None: ...

    async def forget_voice(self, voice_id: VoiceId) -> EnrolledVoice | VoiceForgotten | None: ...


async def keep_calling_in(
    front_desk: FrontDesk,
    clock: Clock,
    haiku: Callable[[], HaikuUse],
    *,
    ended: asyncio.Future[datetime],
    told: Callable[[Orders], None],
) -> None:
    while True:
        ended_ago = clock.now() - ended.result() if ended.done() else None
        orders = await front_desk.call_in(SessionNow(haiku(), ended_ago))
        if orders is not None:
            told(orders)
            if ended_ago is not None:
                return
        if ended_ago is not None:
            await clock.sleep(_TELLS_ITS_END_EVERY_SECONDS)
            continue
        await first_done(clock.sleep(_CALLS_EVERY_SECONDS), ended)


@dataclass(frozen=True)
class ReadVoices:
    pass


@dataclass(frozen=True)
class KeptVoice:
    voice: EnrolledVoice
    version: int


@dataclass(frozen=True)
class VoicesKept:
    voices: tuple[KeptVoice, ...]


@dataclass(frozen=True)
class KeepVoice:
    voice: EnrolledVoice
    version: int | None

    @property
    def voice_id(self) -> VoiceId:
        return self.voice.id


@dataclass(frozen=True)
class ForgetVoice:
    voice_id: VoiceId
    version: int | None


type VoiceChange = KeepVoice | ForgetVoice


def what_stands(kept: KeptVoice | VoiceForgotten | None, change: VoiceChange) -> KeptVoice | VoiceForgotten:
    if isinstance(kept, VoiceForgotten):
        return kept
    match change:
        case KeepVoice(voice, version):
            if kept is not None and (voice == kept.voice or version != kept.version):
                return kept
            return KeptVoice(voice, (version or 0) + 1)
        case ForgetVoice(_, version):
            if kept is not None and version not in (None, kept.version):
                return kept
            return VoiceForgotten()


type FromSession = SessionNow | ReadVoices | VoiceChange

SESSION_PATH = "/session"
CODE_PATH = "/session/code"


def secret_header(session_secret: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {session_secret}"}


def secret_carried(headers: Mapping[str, str]) -> str:
    return headers.get("Authorization", "").removeprefix("Bearer ")
