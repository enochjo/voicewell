"""The words of a session: every Phone's heard words, each row of one voice's lined up, picked from and made final."""

import bisect
import math
from collections import defaultdict
from typing import NamedTuple

from voicewell.session.config import WordsAndLines
from voicewell.session.hearing import Beat, Heard, HeardBeat
from voicewell.session.trace import HeardWord
from voicewell.session.transcript.changes import Word
from voicewell.session.transcript.sayings import Sayings
from voicewell.session.transcript.who_said_it import Merged, Moved, WhoSaidIt
from voicewell.session.transcript.word_scorer import Kind, Spot, WordScorerNumbers, spots_of, surest
from voicewell.session.transcript.word_statistics import WordStatistics
from voicewell.shared import languages


class FinalWord(NamedTuple):
    """A word final now, and its voice."""

    word: Word
    voice: int

    @property
    def start(self) -> float:
        return self.word.start


class Picked(NamedTuple):
    """The words picked at a beat: those `final` now, in the order said, and each voice's that may still change."""

    final: list[FinalWord]
    provisional: dict[int, list[Word]]


class _FinalSpot(NamedTuple):
    """A spot made final: from `start` to `end`, its surest word heard on the Phone named `phone`, at the pick
    counted from 0, `pick`."""

    start: float
    end: float
    phone: str
    pick: int


class Words:
    """Picks what each voice said from every Phone's heard words. A word is final once every Grid run hearing it is heard,
    on every Phone still heard; one arriving where its voice's words are final already is dropped. Words are written in
    the Source languages' own scripts and those they borrow where the speech model heard any, else in its likeliest."""

    def __init__(
        self,
        source_languages: frozenset[str],
        entries: WordsAndLines,
        scorer: WordScorerNumbers,
        who: WhoSaidIt,
        say: Sayings,
    ) -> None:
        # The session's Source languages, from the next beat on.
        self.source_languages = source_languages
        self._statistics = WordStatistics(entries)
        self._scorer = scorer
        self._who = who
        self._say = say
        # Every word heard and not yet picked from or dropped, with how many picks came before it arrived.
        self._heard: dict[HeardWord, int] = {}
        self._picks = 0
        # The last beat each Phone still heard was heard at, by its name; and up to where every word is final.
        self._heard_at: dict[str, Beat] = {}
        self._final_to = -math.inf
        # Each spot made final, by its voice, in order of start; and the longest of them, so those a spot overlaps are
        # found among the few starting just before it ends.
        self._final_spots: dict[int, list[_FinalSpot]] = defaultdict(list)
        self._longest_spot = 0.0

    def take(self, heard_beat: HeardBeat) -> Picked:
        """Picks from every word heard so far, `heard_beat`'s with them, once Who said it has heard its Turns."""
        for heard in heard_beat.heard:
            self._heard_at[heard.phone] = heard_beat.beat
            self._heard.update(dict.fromkeys(self._words_of(heard, heard_beat.beat), self._picks))
        return self._pick(heard_beat.beat)

    def heard_to_the_end(self, phone: str) -> Picked:
        """Picks again now that `phone`, every Grid run of it heard, holds back no other Phone's words."""
        last = self._heard_at.pop(phone, None)
        return Picked([], {}) if last is None else self._pick(last)

    def follow(self, change: Merged | Moved) -> None:
        """Has the words made final go on as the voice's they are now."""
        match change:
            case Merged(merged, into):
                self._final_spots[into] += self._final_spots.pop(merged, [])
            case Moved(was, into):
                for spot in self._final_spots.pop(was, []):
                    goes_on = into if change.took(spot.phone, spot.start, spot.end) else was
                    self._final_spots[goes_on].append(spot)
        self._final_spots[change.into].sort()

    def _pick(self, beat: Beat) -> Picked:
        picked = Picked([], {})
        weighed: list[HeardWord] = []
        final_to = self._all_heard_to()
        for voice, row in self._rows().items():
            for spot in spots_of(row):
                late_for = self._final_already(voice, spot)
                if spot.end >= final_to:
                    if late_for is None and (shown := self._shown(spot)) is not None:
                        picked.provisional.setdefault(voice, []).append(_word(shown, beat))
                    continue
                for heard in spot.heard:
                    del self._heard[heard]
                if late_for is not None:
                    self._say.word_dropped(spot, late_for.start, late_for.end, late_for.phone)
                    continue
                self._make_final(voice, spot)
                shown = self._shown(spot)
                if shown is not None:
                    picked.final.append(FinalWord(_word(shown, beat), voice))
                if self._say.keeps:
                    weighed += spot.heard
                    self._say.word_weighed(spot, self._scorer.chances(spot), (shown or surest(spot.heard)).phone)
                    if shown is not None:
                        self._who.say_why(shown)
        self._picks += 1
        self._say.words_taken(weighed)
        picked.final.sort(key=lambda final: final.start)
        return picked

    def _all_heard_to(self) -> float:
        """Up to where every word is final: never moving back, and everywhere with no Phone still heard."""
        if not self._heard_at:
            return math.inf
        self._final_to = max(self._final_to, min(at.heard_to for at in self._heard_at.values()))
        return self._final_to

    def _rows(self) -> dict[int, list[HeardWord]]:
        """Each voice's row of the words not yet picked from; those heard where nobody was yet heard talking wait."""
        rows: dict[int, list[HeardWord]] = defaultdict(list)
        for word in self._heard:
            if (voice := self._who.voice_of(word.phone, word.start, word.end)) is not None:
                rows[voice].append(word)
        return rows

    def _shown(self, spot: Spot) -> HeardWord | None:
        """The word shown at `spot`, as the Phone surest of it heard it, or None for nothing said there."""
        shown = self._scorer.shown(spot)
        match shown.kind:
            case Kind.NOTHING:
                return None
            case Kind.WORD:
                return surest(word for word in spot.heard if word.spelling == shown.spelling)

    def _make_final(self, voice: int, spot: Spot) -> None:
        made = _FinalSpot(spot.start, spot.end, surest(spot.heard).phone, self._picks)
        bisect.insort(self._final_spots[voice], made)
        self._longest_spot = max(self._longest_spot, spot.end - spot.start)

    def _final_already(self, voice: int, spot: Spot) -> _FinalSpot | None:
        """A spot of `voice`'s row that `spot` overlaps, made final before any of `spot`'s words arrived, if any."""
        arrived = min(self._heard[heard] for heard in spot.heard)
        made = self._final_spots[voice]
        place = bisect.bisect_left(made, spot.end, key=lambda made_spot: made_spot.start)
        while place > 0 and (made_spot := made[place - 1]).start > spot.start - self._longest_spot:
            if made_spot.end > spot.start and made_spot.pick < arrived:
                return made_spot
            place -= 1
        return None

    def _words_of(self, heard: Heard, beat: Beat) -> list[HeardWord]:
        """The words `heard`'s Phone heard in its Grid run at `beat`."""
        # One language's word list would push the others' words out, so it is leant on only where all name the same.
        named = {languages.word_list(code) for code in self.source_languages}
        word_list = named.pop() if len(named) == 1 else None
        return [
            HeardWord(heard.phone, beat.number, word.text, word.start, word.end, word.sureness)
            for word in self._statistics.words(heard.guesses, self._in_source_scripts, word_list)
        ]

    def _in_source_scripts(self, spelling: str) -> bool:
        return languages.in_their_scripts(spelling, self.source_languages)


def _word(shown: HeardWord, beat: Beat) -> Word:
    """`shown` as a line holds it, picked at `beat`."""
    return Word(shown.spelling, shown.start, shown.end, beat.at, shown.phone)
