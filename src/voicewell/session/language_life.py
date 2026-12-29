from dataclasses import dataclass


@dataclass(frozen=True)
class ReadOn:
    pass


type LanguageNow = ReadOn


@dataclass(frozen=True)
class LastReaderLeft:
    pass


@dataclass(frozen=True)
class ReaderCame:
    pass


@dataclass(frozen=True)
class NobodyCameBack:
    pass


type LanguageHappening = LastReaderLeft | ReaderCame | NobodyCameBack


def after(_language: LanguageNow | None, happened: LanguageHappening) -> LanguageNow | None:
    match happened:
        case LastReaderLeft():
            return ReadOn()
        case ReaderCame() | NobodyCameBack():
            return None
