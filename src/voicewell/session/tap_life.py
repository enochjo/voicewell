from array import array
from dataclasses import dataclass


@dataclass(frozen=True)
class RunsOn:
    taken: int


@dataclass(frozen=True)
class EndsSoon:
    still_to_come: int


@dataclass(frozen=True)
class IsWhole:
    pass


type TappedSound = RunsOn | EndsSoon | IsWhole


@dataclass(frozen=True)
class SoundCame:
    samples: int


@dataclass(frozen=True)
class TappedAgain:
    after_samples: int


type TapHappening = SoundCame | TappedAgain


def begun() -> RunsOn:
    return RunsOn(taken=0)


def after(sound: TappedSound, happened: TapHappening) -> TappedSound:
    then: TappedSound
    match sound:
        case RunsOn():
            then = _after_runs_on(sound, happened)
        case EndsSoon():
            then = _after_ends_soon(sound, happened)
        case IsWhole():
            then = sound
    return then


def _after_runs_on(sound: RunsOn, happened: TapHappening) -> RunsOn | EndsSoon | IsWhole:
    match happened:
        case SoundCame(samples):
            return RunsOn(sound.taken + samples)
        case TappedAgain(after_samples):
            return IsWhole() if sound.taken >= after_samples else EndsSoon(after_samples - sound.taken)


def _after_ends_soon(sound: EndsSoon, happened: TapHappening) -> EndsSoon | IsWhole:
    match happened:
        case SoundCame(samples):
            return IsWhole() if samples >= sound.still_to_come else EndsSoon(sound.still_to_come - samples)
        case TappedAgain():
            return sound


def its_own(sound: TappedSound, came: array[int]) -> array[int]:
    match sound:
        case RunsOn():
            return came
        case EndsSoon(still_to_come):
            return came[:still_to_come]
        case IsWhole():
            return came[:0]


def is_whole(sound: TappedSound) -> bool:
    match sound:
        case IsWhole():
            return True
        case RunsOn() | EndsSoon():
            return False
