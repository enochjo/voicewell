from dataclasses import dataclass


@dataclass(frozen=True)
class GoingOn:
    pass


@dataclass(frozen=True)
class Over:
    pass


type SessionStands = GoingOn | Over


@dataclass(frozen=True)
class Ends:
    pass


type SessionHappening = Ends


def begun() -> GoingOn:
    return GoingOn()


def after(session: SessionStands, happened: SessionHappening) -> SessionStands:
    match session, happened:
        case ((GoingOn() | Over()), Ends()):
            return Over()


def is_over(session: SessionStands) -> bool:
    match session:
        case GoingOn():
            return False
        case Over():
            return True
