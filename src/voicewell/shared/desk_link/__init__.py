"""All that a session and the Front desk say to each other: what its GPU is started with, its calls in, and its Group's
Enrolled voices. The session asks and the Front desk answers; `adapter` is the session's end, `desk_end` the Front desk's.
A session may be older than a Front desk deployed since, so give a field added to any record here a default, and rename
none."""

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

from voicewell.shared.clock import Clock
from voicewell.shared.settings import as_environment

__all__ = [
    "CODE_PATH",
    "SESSION_MEMORY_GB",
    "SESSION_PORT",
    "EnrolledVoice",
    "ForgetVoice",
    "FrontDesk",
    "HaikuUse",
    "KeepVoice",
    "KeptVoice",
    "Orders",
    "SessionNow",
    "SessionOrder",
    "VoiceChange",
    "VoiceForgotten",
    "keep_calling_in",
    "secret_header",
]

# The GPU memory, in GB, that hearing a session needs. The Front desk can't read it from the session's own code.
SESSION_MEMORY_GB = 16
# Where on its GPU a session serves its Phones, which its tunnel leads to.
SESSION_PORT = 8080

# How often a session calls in, which is how long the owner's end may take to reach its Phones. Guessed.
CALLS_EVERY_SECONDS = 10
# How long after an ended session's call got no answer it calls again. Guessed.
TELLS_ITS_END_EVERY_SECONDS = 2


@dataclass(frozen=True)
class SessionOrder:
    """All that a session is started with. Each field is a variable of its GPU's environment, by its name in capitals, as
    `read_settings` reads it back there."""

    # Shows the Front desk which session asks it anything.
    session_secret: str
    # Such as https://voicewell.stream.
    front_desk_address: str
    # What lets a Phone in as the Host's, and as a Guest's, for as long as the session runs.
    host_key: str
    guest_key: str
    # When the session ends itself if nothing else has, before RunPod stops its GPU.
    end_by: datetime
    anthropic_api_key: str
    # Named as Hugging Face's library reads it.
    hf_token: str

    def environment(self) -> dict[str, str]:
        """This order as its GPU's environment, with where its start script fetches our code, CODE_ADDRESS, and the header it
        fetches it with, CODE_HEADER."""
        ((name, value),) = secret_header(self.session_secret).items()
        address = self.front_desk_address.rstrip("/") + CODE_PATH
        return as_environment(self) | {"CODE_ADDRESS": address, "CODE_HEADER": f"{name}: {value}"}


@dataclass(frozen=True)
class HaikuUse:
    """Every token Anthropic has charged for so far, read and written, and for which `model`, by Anthropic's name for it."""

    model: str
    input_tokens: int
    output_tokens: int

    def and_more(self, input_tokens: int, output_tokens: int) -> "HaikuUse":
        """This, and `input_tokens` more read and `output_tokens` more written."""
        return HaikuUse(self.model, self.input_tokens + input_tokens, self.output_tokens + output_tokens)


@dataclass(frozen=True)
class SessionNow:
    """What a session says each time it calls in, first as soon as it can let Phones in: Haiku's use since it began, and how
    long ago it ended, None while it goes on. The two clocks may differ, so it gives no time."""

    haiku: HaikuUse
    ended_ago: timedelta | None


@dataclass(frozen=True)
class Orders:
    """What a call in is answered: whether the Host's Credits are low, and whether the session is to end now."""

    credits_low: bool
    end: bool


@dataclass(frozen=True)
class EnrolledVoice:
    """One person a Group remembers, by an `id` that never changes: their Voice name, and the voiceprint pooled from their
    speech."""

    id: str
    name: str
    voiceprint: tuple[float, ...]


@dataclass(frozen=True)
class VoiceForgotten:
    """That an Enrolled voice isn't kept, as it, or its whole Group, was forgotten."""


class FrontDesk(Protocol):
    """A session's port to the Front desk. None means it didn't answer, as while it restarts, and may have heard all the same:
    asking again does no harm. A voice changed or forgotten elsewhere, since this last read or kept it, stays so."""

    async def call_in(self, now: SessionNow) -> Orders | None:
        """Tells the Front desk how the session is `now`. `keep_calling_in` does so for as long as it must."""
        ...

    async def voices(self) -> tuple[EnrolledVoice, ...] | None:
        """Every Enrolled voice of the session's Group."""
        ...

    async def keep_voice(self, voice: EnrolledVoice) -> EnrolledVoice | VoiceForgotten | None:
        """Has `voice`, new or changed, kept in its Group. Answers how it is kept now: as asked, or as changed elsewhere."""
        ...

    async def forget_voice(self, voice_id: str) -> EnrolledVoice | VoiceForgotten | None:
        """Has the voice whose id is `voice_id` forgotten. Answers so, or how it is kept now, as changed elsewhere."""
        ...


async def keep_calling_in(
    front_desk: FrontDesk,
    clock: Clock,
    haiku: Callable[[], HaikuUse],
    ended: asyncio.Future[datetime],
    told: Callable[[Orders], None],
) -> None:
    """Calls in at once, regularly, and as soon as `ended` holds when the session ended, handing `told` each answer. Returns
    once that has been answered, however many tries it takes."""
    while True:
        ended_ago = clock.now() - ended.result() if ended.done() else None
        orders = await front_desk.call_in(SessionNow(haiku(), ended_ago))
        if orders is not None:
            told(orders)
            if ended_ago is not None:
                return
        if ended_ago is not None:
            await clock.sleep(TELLS_ITS_END_EVERY_SECONDS)
            continue
        waiting = asyncio.ensure_future(clock.sleep(CALLS_EVERY_SECONDS))
        try:
            await asyncio.wait((waiting, ended), return_when=asyncio.FIRST_COMPLETED)
        finally:
            waiting.cancel()


# What the two ends of the link say it in, and nobody else needs but the Front desk's Groups, which keep the voices.


@dataclass(frozen=True)
class ReadVoices:
    """Asks for every Enrolled voice of the session's Group."""


@dataclass(frozen=True)
class KeptVoice:
    """An Enrolled voice as its Group keeps it. Its `version` goes up at each change."""

    voice: EnrolledVoice
    version: int


@dataclass(frozen=True)
class VoicesKept:
    """Every Enrolled voice of a Group."""

    voices: tuple[KeptVoice, ...]


@dataclass(frozen=True)
class KeepVoice:
    """Has `voice` kept, in place of its `version`, the last the session knew, or None for a new one."""

    voice: EnrolledVoice
    version: int | None


@dataclass(frozen=True)
class ForgetVoice:
    """Has the voice whose id is `voice_id` forgotten, as it was at `version`, or None for one it never heard was kept."""

    voice_id: str
    version: int | None


type VoiceChange = KeepVoice | ForgetVoice

# Everything a session asks the Front desk, all in one place there, each answered on its own.
type FromSession = SessionNow | ReadVoices | VoiceChange

SESSION_PATH = "/session"
# Where a session's GPU fetches the code it runs, as a .tar.gz.
CODE_PATH = "/session/code"


def secret_header(session_secret: str) -> dict[str, str]:
    """The header that shows which session asks, by its `session_secret`."""
    return {"Authorization": f"Bearer {session_secret}"}


def secret_carried(headers: Mapping[str, str]) -> str:
    """The secret an ask that arrived with `headers` carries, or "" for none."""
    return headers.get("Authorization", "").removeprefix("Bearer ")
