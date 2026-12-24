"""The words of a session: every Phone's heard words, each row of one voice's lined up, picked from and made final."""

import bisect
import math
from collections import defaultdict
from functools import cache
from typing import NamedTuple

import regex

from voicewell.session.hearing import Beat, Heard, HeardBeat
from voicewell.session.transcript.changes import Word
from voicewell.session.transcript.decoding import Decoder
from voicewell.session.transcript.events import CandidateWeighed, SpotWeighed, WordDropped, WordsTaken
from voicewell.session.transcript.who_said_it import Merged, Moved, WhoSaidIt
from voicewell.session.transcript.word_scorer import HeardWord, Kind, Spot, WordScorerNumbers, spots_of, surest
from voicewell.session.watcher import Watcher
from voicewell.shared.languages import LANGUAGES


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
    on every Phone that keeps up; one arriving late, where its voice's words are final already, is dropped. Words are written in
    the Source languages' own scripts and those they borrow where the speech model heard any, else in its likeliest."""

    def __init__(
        self, decoder: Decoder, scorer: WordScorerNumbers, who: WhoSaidIt, line_pause_seconds: float, watcher: Watcher
    ) -> None:
        self._decoder = decoder
        self._line_pause_seconds = line_pause_seconds
        self._scorer = scorer
        self._who = who
        self._watcher = watcher
        # Every word heard and not yet picked from or dropped, with how many picks came before it arrived.
        self._heard: dict[HeardWord, int] = {}
        self._picks = 0
        # The name of each Phone still heard, and the latest beat heard: every Phone that keeps up was heard at it.
        self._phones: set[str] = set()
        self._latest = Beat(0)
        # Each spot made final, by its voice, in order of start; and the longest of them, so those a spot overlaps are
        # found among the few starting just before it ends.
        self._final_spots: dict[int, list[_FinalSpot]] = defaultdict(list)
        self._longest_spot = 0.0

    def take(self, heard_beat: HeardBeat, source_languages: frozenset[str]) -> Picked:
        """Picks from every word heard so far, `heard_beat`'s with them, written as `source_languages` are, once Who said it
        has heard its Turns."""
        self._latest = max(self._latest, heard_beat.beat)
        for heard in heard_beat.heard:
            self._phones.add(heard.phone)
            words = self._words_of(heard, heard_beat.beat, source_languages)
            self._heard.update(dict.fromkeys(words, self._picks))
        return self._pick(heard_beat.beat)

    def heard_to_the_end(self, phone: str) -> Picked:
        """Picks again now that every Grid run of `phone` is heard, as with no other Phone still heard, every word is final."""
        self._phones.discard(phone)
        return self._pick(self._latest)

    @property
    def final_to(self) -> float:
        """Up to where every word is final."""
        return self._latest.heard_to

    @property
    def heard_to(self) -> float:
        """How far every Phone that keeps up was heard, or infinity with none still heard."""
        return self._latest.at if self._phones else math.inf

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
        final_to = self.final_to if self._phones else math.inf
        for voice, row in self._rows().items():
            for spot in spots_of(row):
                late_for = self._final_already(voice, spot)
                if spot.end >= final_to or self._heard_again(spot, beat):
                    if late_for is None and (shown := self._shown(spot)) is not None:
                        picked.provisional.setdefault(voice, []).append(_word(shown, beat))
                    continue
                for heard in spot.heard:
                    del self._heard[heard]
                if late_for is not None:
                    self._watcher.saw(
                        WordDropped(
                            surest(spot.heard), spot.start, spot.end, late_for.start, late_for.end, late_for.phone
                        )
                    )
                    continue
                self._make_final(voice, spot)
                shown = self._shown(spot)
                if shown is not None:
                    picked.final.append(FinalWord(_word(shown, beat), voice))
                if self._watcher.keeps:
                    weighed += spot.heard
                    self._tell_weighed(spot, shown)
        self._picks += 1
        if weighed:
            self._watcher.saw(WordsTaken(tuple(weighed)))
        picked.final.sort(key=lambda final: final.start)
        return picked

    def _heard_again(self, spot: Spot, beat: Beat) -> bool:
        """Whether a word of `spot`, heard at `beat`, is heard again at its Phone's next, as one cut off by the end of its
        window may be: when many beats of a Phone are heard late, the next follows at once."""
        return spot.end >= beat.heard_to and any(
            word.grid_run == beat.number and word.phone in self._phones for word in spot.heard
        )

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

    def _tell_weighed(self, spot: Spot, shown: HeardWord | None) -> None:
        weighed = [
            CandidateWeighed(candidate.spelling if candidate.kind is Kind.WORD else None, chance)
            for candidate, chance in zip(spot.candidates, self._scorer.chances(spot), strict=True)
        ]
        likeliest_first = tuple(sorted(weighed, key=lambda candidate: -candidate.chance))
        phone = (shown or surest(spot.heard)).phone
        self._watcher.saw(SpotWeighed(phone, spot.start, spot.end, likeliest_first))
        if shown is not None:
            self._who.tell_whose(shown)

    def _make_final(self, voice: int, spot: Spot) -> None:
        made = _FinalSpot(spot.start, spot.end, surest(spot.heard).phone, self._picks)
        bisect.insort(self._final_spots[voice], made)
        self._longest_spot = max(self._longest_spot, spot.end - spot.start)

    def _final_already(self, voice: int, spot: Spot) -> _FinalSpot | None:
        """A spot of `voice`'s row, made final before any of `spot`'s words arrived, that `spot` overlaps, or that begins less
        than a line's pause after another it follows: said within one line, it has no place left in it. None if there is none."""
        arrived = min(self._heard[heard] for heard in spot.heard)
        made = self._final_spots[voice]
        after = place = bisect.bisect_left(made, spot.end, key=lambda made_spot: made_spot.start)
        while place > 0 and (made_spot := made[place - 1]).start > spot.start - self._longest_spot:
            if made_spot.end > spot.start and made_spot.pick < arrived:
                return made_spot
            place -= 1
        if 0 < after < len(made) and max(made[after - 1].pick, made[after].pick) < arrived:
            within_a_line = made[after].start - made[after - 1].end < self._line_pause_seconds
            return made[after] if within_a_line else None
        return None

    def _words_of(self, heard: Heard, beat: Beat, source_languages: frozenset[str]) -> list[HeardWord]:
        """The words `heard`'s Phone heard in its Grid run at `beat`."""
        in_their_scripts = _written_in(source_languages)
        return [
            HeardWord(heard.phone, beat.number, word.text, word.start, word.end, word.sureness)
            for word in self._decoder.words(
                heard.guesses, lambda spelling: in_their_scripts.fullmatch(spelling) is not None
            )
        ]


def _word(shown: HeardWord, beat: Beat) -> Word:
    """`shown` as a line holds it, picked at `beat`."""
    return Word(shown.spelling, shown.start, shown.end, beat.at, shown.phone)


@cache
def _written_in(source_languages: frozenset[str]) -> regex.Pattern[str]:
    """Matches what is written only in scripts `source_languages` write in, their own or borrowed, and in what every script
    shares: digits, punctuation, marks."""
    # Unicode's Common and Inherited scripts hold what every script shares.
    scripts = {"Zyyy", "Zinh"}
    for code in source_languages:
        scripts.update(LANGUAGES[code].scripts, LANGUAGES[code].borrows)
    return regex.compile("[" + "".join(rf"\p{{sc={script}}}" for script in sorted(scripts)) + "]*")
