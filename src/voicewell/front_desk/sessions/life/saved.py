from voicewell.front_desk.sessions.life.stages import (
    AskedToEnd,
    Booting,
    Gone,
    Leaving,
    Live,
    Loading,
    NearlyReady,
    Over,
    Renting,
    SettingUp,
    Stage,
    ToldToEnd,
    ToRent,
)
from voicewell.shared.wire import read_any_version


def stage_saved(text: str) -> Stage:
    saved = read_any_version(text, Stage | SettingUp | Leaving)
    match saved:
        case SettingUp():
            return _setting_up_before(saved)
        case Leaving():
            return _leaving_before(saved)
        case (ToRent() | Renting() | Booting() | Loading() | NearlyReady() | Live()) | (
            AskedToEnd() | ToldToEnd() | Over() | Gone()
        ):
            return saved


def _setting_up_before(saved: SettingUp) -> Booting | Loading | NearlyReady:
    match saved.got_to:
        case "rented":
            return Booting(saved.cost, saved.seen_at, saved.not_listed_since)
        case "running":
            return Loading(saved.cost, saved.seen_at, saved.not_listed_since)
        case "calling_in":
            return NearlyReady(saved.cost, saved.seen_at, saved.not_listed_since)


def _leaving_before(saved: Leaving) -> AskedToEnd | ToldToEnd:
    asked_at, told_at = saved.asked_at, saved.told_at
    return (
        AskedToEnd(saved.cost, saved.seen_at, asked_at=asked_at)
        if told_at is None
        else ToldToEnd(saved.cost, asked_at, told_at=told_at)
    )
