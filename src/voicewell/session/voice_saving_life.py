from dataclasses import dataclass

from voicewell.shared.desk_link import VoiceAnswer


@dataclass(frozen=True)
class Saved:
    voice: VoiceAnswer


@dataclass(frozen=True)
class Changed:
    voice: VoiceAnswer
    kept: VoiceAnswer


@dataclass(frozen=True)
class AskedToKeep:
    voice: VoiceAnswer


type VoiceSaving = Saved | Changed | AskedToKeep


@dataclass(frozen=True)
class IsRemembered:
    voice: VoiceAnswer


@dataclass(frozen=True)
class IsAsked:
    pass


@dataclass(frozen=True)
class IsKeptAs:
    answer: VoiceAnswer


type VoiceSavingHappening = IsRemembered | IsAsked | IsKeptAs


def begun(voice: VoiceAnswer) -> Saved:
    return Saved(voice)


def after(saving: VoiceSaving | None, happened: VoiceSavingHappening) -> VoiceSaving | None:
    then: VoiceSaving | None
    match saving:
        case None:
            then = _after_nothing(happened)
        case Saved():
            then = _after_saved(saving, happened)
        case Changed():
            then = _after_changed(saving, happened)
        case AskedToKeep():
            then = _after_asked(saving, happened)
    return then


def _after_nothing(happened: VoiceSavingHappening) -> Saved | Changed | None:
    match happened:
        case IsRemembered():
            return _after_saved(Saved("forgotten"), happened)
        case IsAsked() | IsKeptAs():
            return None


def _after_saved(saving: Saved, happened: VoiceSavingHappening) -> Saved | Changed:
    match happened:
        case IsRemembered(voice):
            return _held_against(voice, kept=saving.voice)
        case IsAsked() | IsKeptAs():
            return saving


def _after_changed(saving: Changed, happened: VoiceSavingHappening) -> Saved | Changed | AskedToKeep:
    match happened:
        case IsRemembered(voice):
            return _held_against(voice, kept=saving.kept)
        case IsAsked():
            return AskedToKeep(saving.voice)
        case IsKeptAs():
            return saving


def _after_asked(saving: AskedToKeep, happened: VoiceSavingHappening) -> Saved | Changed | AskedToKeep:
    match happened:
        case IsRemembered(voice):
            return AskedToKeep(voice)
        case IsAsked():
            return saving
        case IsKeptAs(answer):
            return _held_against(saving.voice, kept=answer)


def _held_against(voice: VoiceAnswer, *, kept: VoiceAnswer) -> Saved | Changed:
    return Saved(voice) if voice == kept else Changed(voice, kept=kept)


def voice_in(saving: VoiceSaving) -> VoiceAnswer:
    match saving:
        case Saved(voice) | Changed(voice) | AskedToKeep(voice):
            return voice


def is_saved(saving: VoiceSaving) -> bool:
    match saving:
        case Saved():
            return True
        case Changed() | AskedToKeep():
            return False


def is_asked_for(saving: VoiceSaving) -> bool:
    match saving:
        case AskedToKeep():
            return True
        case Saved() | Changed():
            return False
