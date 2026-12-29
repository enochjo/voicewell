from dataclasses import dataclass, replace

import numpy as np
import numpy.typing as npt

from voicewell.session.ids import VoiceNumber

type Vector = npt.NDArray[np.float64]


@dataclass(frozen=True)
class Sounded:
    direction: Vector
    seconds: float


@dataclass(frozen=True)
class SoFar:
    heard: Sounded


@dataclass(frozen=True)
class SoFarLike:
    heard: Sounded
    voice: VoiceNumber


@dataclass(frozen=True)
class Whole:
    heard: Sounded
    voice: VoiceNumber


@dataclass(frozen=True)
class Named:
    heard: Sounded
    voice: VoiceNumber


type SaidBySomeone = SoFar | SoFarLike | Whole | Named


@dataclass(frozen=True)
class HeardSoFar:
    heard: Sounded


@dataclass(frozen=True)
class SoundsLike:
    voice: VoiceNumber


@dataclass(frozen=True)
class SoundsLikeNobody:
    pass


@dataclass(frozen=True)
class HeardWhole:
    heard: Sounded
    voice: VoiceNumber


@dataclass(frozen=True)
class SoundsMoreLike:
    voice: VoiceNumber


@dataclass(frozen=True)
class VoicesJoined:
    joins: VoiceNumber
    into: VoiceNumber


@dataclass(frozen=True)
class NamedByHand:
    voice: VoiceNumber


@dataclass(frozen=True)
class TurnWent:
    pass


type VoiceHappening = (
    HeardSoFar | SoundsLike | SoundsLikeNobody | HeardWhole | SoundsMoreLike | VoicesJoined | NamedByHand | TurnWent
)


def after(turn: SaidBySomeone | None, happened: VoiceHappening) -> SaidBySomeone | None:
    then: SaidBySomeone | None
    match turn:
        case None:
            then = _after_nothing(happened)
        case SoFar():
            then = _after_so_far(turn, happened)
        case SoFarLike():
            then = _after_so_far_like(turn, happened)
        case Whole():
            then = _after_whole(turn, happened)
        case Named():
            then = _after_named(turn, happened)
    return then


def _after_nothing(happened: VoiceHappening) -> SoFar | Whole | None:
    match happened:
        case HeardSoFar(heard):
            return SoFar(heard)
        case HeardWhole(heard, voice):
            return Whole(heard, voice)
        case SoundsLike() | SoundsLikeNobody() | SoundsMoreLike() | VoicesJoined() | NamedByHand() | TurnWent():
            return None


def _after_so_far(turn: SoFar, happened: VoiceHappening) -> SoFar | SoFarLike | Whole | Named | None:
    match happened:
        case HeardSoFar(heard):
            return SoFar(heard)
        case SoundsLike(voice):
            return SoFarLike(turn.heard, voice)
        case HeardWhole(heard, voice):
            return Whole(heard, voice)
        case NamedByHand(voice):
            return Named(turn.heard, voice)
        case TurnWent():
            return None
        case SoundsLikeNobody() | SoundsMoreLike() | VoicesJoined():
            return turn


def _after_so_far_like(turn: SoFarLike, happened: VoiceHappening) -> SoFar | SoFarLike | Whole | Named | None:
    match happened:
        case SoundsLikeNobody():
            return SoFar(turn.heard)
        case VoicesJoined(joins, into) if turn.voice == joins:
            return SoFarLike(turn.heard, into)
        case SoundsLike(voice):
            return SoFarLike(turn.heard, voice)
        case HeardSoFar(heard):
            return SoFar(heard)
        case HeardWhole(heard, voice):
            return Whole(heard, voice)
        case NamedByHand(voice):
            return Named(turn.heard, voice)
        case TurnWent():
            return None
        case SoundsMoreLike() | VoicesJoined():
            return turn


def _after_whole(turn: Whole, happened: VoiceHappening) -> Whole | Named | None:
    match happened:
        case HeardWhole(heard, voice):
            return Whole(heard, voice)
        case SoundsMoreLike(voice):
            return replace(turn, voice=voice)
        case VoicesJoined(joins, into) if turn.voice == joins:
            return replace(turn, voice=into)
        case NamedByHand(voice):
            return Named(turn.heard, voice)
        case TurnWent():
            return None
        case HeardSoFar() | SoundsLike() | SoundsLikeNobody() | VoicesJoined():
            return turn


def _after_named(turn: Named, happened: VoiceHappening) -> Named:
    match happened:
        case HeardWhole(heard):
            return replace(turn, heard=heard)
        case VoicesJoined(joins, into) if turn.voice == joins:
            return replace(turn, voice=into)
        case NamedByHand(voice):
            return replace(turn, voice=voice)
        case HeardSoFar() | SoundsLike() | SoundsLikeNobody() | SoundsMoreLike() | VoicesJoined() | TurnWent():
            return turn


def voice_of(turn: SaidBySomeone | None) -> VoiceNumber | None:
    match turn:
        case None | SoFar():
            return None
        case SoFarLike(voice=voice) | Whole(voice=voice) | Named(voice=voice):
            return voice


def voice_as_heard(turn: SaidBySomeone | None) -> VoiceNumber | None:
    match turn:
        case Whole(voice=voice):
            return voice
        case None | SoFar() | SoFarLike() | Named():
            return None


def voice_by_hand(turn: SaidBySomeone | None) -> VoiceNumber | None:
    match turn:
        case Named(voice=voice):
            return voice
        case None | SoFar() | SoFarLike() | Whole():
            return None


def heard_in(turn: SaidBySomeone) -> Sounded:
    match turn:
        case SoFar(heard) | SoFarLike(heard) | Whole(heard) | Named(heard):
            return heard


def tells_whose(turn: SaidBySomeone) -> bool:
    match turn:
        case SoFar() | SoFarLike():
            return False
        case Whole() | Named():
            return True
