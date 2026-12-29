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
    voice: VoiceNumber | None


@dataclass(frozen=True)
class Whole:
    heard: Sounded
    voice: VoiceNumber


@dataclass(frozen=True)
class Named:
    heard: Sounded
    voice: VoiceNumber


type SaidBySomeone = SoFar | Whole | Named


@dataclass(frozen=True)
class HeardSoFar:
    heard: Sounded


@dataclass(frozen=True)
class SoundsLike:
    voice: VoiceNumber | None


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


type VoiceHappening = HeardSoFar | SoundsLike | HeardWhole | SoundsMoreLike | VoicesJoined | NamedByHand | TurnWent


def after(turn: SaidBySomeone | None, happened: VoiceHappening) -> SaidBySomeone | None:
    then: SaidBySomeone | None
    match turn:
        case None:
            then = _after_nothing(happened)
        case SoFar():
            then = _after_so_far(turn, happened)
        case Whole():
            then = _after_whole(turn, happened)
        case Named():
            then = _after_named(turn, happened)
    return then


def _after_nothing(happened: VoiceHappening) -> SoFar | Whole | None:
    match happened:
        case HeardSoFar(heard):
            return SoFar(heard, None)
        case HeardWhole(heard, voice):
            return Whole(heard, voice)
        case SoundsLike() | SoundsMoreLike() | VoicesJoined() | NamedByHand() | TurnWent():
            return None


def _after_so_far(turn: SoFar, happened: VoiceHappening) -> SoFar | Whole | Named | None:
    match happened:
        case HeardSoFar(heard):
            return SoFar(heard, None)
        case SoundsLike(voice):
            return replace(turn, voice=voice)
        case HeardWhole(heard, voice):
            return Whole(heard, voice)
        case VoicesJoined(joins, into) if turn.voice == joins:
            return replace(turn, voice=into)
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
        case HeardSoFar() | SoundsLike() | VoicesJoined():
            return turn


def _after_named(turn: Named, happened: VoiceHappening) -> Named:
    match happened:
        case HeardWhole(heard):
            return replace(turn, heard=heard)
        case VoicesJoined(joins, into) if turn.voice == joins:
            return replace(turn, voice=into)
        case NamedByHand(voice):
            return replace(turn, voice=voice)
        case HeardSoFar() | SoundsLike() | SoundsMoreLike() | VoicesJoined() | TurnWent():
            return turn


def tells_whose(turn: SaidBySomeone) -> bool:
    match turn:
        case SoFar():
            return False
        case Whole() | Named():
            return True
