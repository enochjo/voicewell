"""The Listener's one fake, for tests (ADR 39)."""

from collections.abc import Sequence
from dataclasses import dataclass

from voicewell.hearing.listener import RATE, Heard, HeardWord, SpeakerTurn, Window

# How long each word of the script lasts, in seconds, one after the other.
WORD_SECONDS = 0.5
# A word is heard only where every hundredth of a second of it holds sound at least this loud, as a share of full scale.
SOUND = 0.01


@dataclass(frozen=True)
class Said:
    """One line of the fake's script: Phone `phone` hears `speaker` say `words`, starting `at` seconds after the
    session's start, each word lasting half a second, one after the other."""

    phone: int
    speaker: str
    at: float
    words: str


class FakeListener:
    """A Listener that hears only its script, whatever the audio holds.

    A Grid run hears every scripted word of its Phone that lies wholly inside its window, where every hundredth of a
    second of the window's audio over the word holds sound, at least 1% of full scale. The Diarizer hears each
    scripted line of its Phone as one turn of its speaker, wherever that turn meets the audio it is owed. A Phone's
    speakers are numbered from 0 in the order the script first gives them for that Phone.
    """

    def __init__(self, script: Sequence[Said]) -> None:
        self._script = script

    async def hear(self, windows: Sequence[Window]) -> list[Heard]:
        return [self._hear(window) for window in windows]

    def _hear(self, window: Window) -> Heard:
        ends_at = window.starts_at + len(window.samples) / RATE
        owed_from = ends_at - window.diarizer_owed / RATE
        lines = [said for said in self._script if said.phone == window.phone]
        speakers = list(dict.fromkeys(said.speaker for said in lines))
        words: list[HeardWord] = []
        turns: list[SpeakerTurn] = []
        for said in lines:
            texts = said.words.split()
            for number, text in enumerate(texts):
                start = said.at + number * WORD_SECONDS
                if window.starts_at <= start and start + WORD_SECONDS <= ends_at and self._sounds(window, start):
                    words.append(HeardWord(text, start, start + WORD_SECONDS))
            start, end = max(said.at, owed_from), min(said.at + len(texts) * WORD_SECONDS, ends_at)
            if start < end:
                turns.append(SpeakerTurn(speakers.index(said.speaker), start, end))
        return Heard(window.phone, tuple(words), tuple(turns))

    @staticmethod
    def _sounds(window: Window, start: float) -> bool:
        first = round((start - window.starts_at) * RATE)
        word = window.samples[first : first + round(WORD_SECONDS * RATE)]
        hundredths = word.reshape(-1, RATE // 100)
        return bool((hundredths.square().mean(dim=1).sqrt() >= SOUND).all())
