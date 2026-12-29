from dataclasses import dataclass


@dataclass(frozen=True)
class Arrives:
    pass


@dataclass(frozen=True)
class HasLeft:
    pass


type Arriving = Arrives | HasLeft


@dataclass(frozen=True)
class PhoneLeft:
    pass


type ArrivingHappening = PhoneLeft


def begun() -> Arrives:
    return Arrives()


def after(arriving: Arriving, happened: ArrivingHappening) -> Arriving:
    match arriving, happened:
        case ((Arrives() | HasLeft()), PhoneLeft()):
            return HasLeft()


def has_left(arriving: Arriving) -> bool:
    match arriving:
        case Arrives():
            return False
        case HasLeft():
            return True
