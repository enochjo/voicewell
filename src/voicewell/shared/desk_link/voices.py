from dataclasses import dataclass
from typing import Literal, NewType

from voicewell.shared.wire import Unread, read_any_version

VoiceId = NewType("VoiceId", str)


@dataclass(frozen=True)
class EnrolledVoice:
    id: VoiceId
    name: str
    voiceprint: tuple[float, ...]


type VoiceAnswer = EnrolledVoice | Literal["forgotten"]


@dataclass(frozen=True)
class KeptVoice:
    voice: EnrolledVoice
    version: int


@dataclass(frozen=True)
class VoiceForgotten:
    pass


type VoiceStanding = KeptVoice | VoiceForgotten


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


def voice_saved(voice: str, version: int) -> KeptVoice:
    return KeptVoice(read_any_version(voice, EnrolledVoice), version)


def standing_told(said: str | Unread) -> VoiceStanding:
    return read_any_version(said, VoiceStanding)


def voices_told(said: str | Unread) -> tuple[KeptVoice, ...]:
    return read_any_version(said, VoicesKept).voices


def what_stands(kept: KeptVoice | None, change: VoiceChange, *, was_forgotten: bool) -> KeptVoice | VoiceForgotten:
    if was_forgotten:
        return VoiceForgotten()
    match change:
        case KeepVoice(voice, version):
            if kept is not None and (voice == kept.voice or version != kept.version):
                return kept
            return KeptVoice(voice, 1 if version is None else version + 1)
        case ForgetVoice(_, version):
            if kept is not None and version not in (None, kept.version):
                return kept
            return VoiceForgotten()
