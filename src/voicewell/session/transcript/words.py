import bisect
import math
from collections import defaultdict
from functools import cache
from typing import NamedTuple

import regex

from voicewell.session.hearing import Beat, Heard, HeardBeat
from voicewell.session.transcript.changes import Word
from voicewell.session.transcript.decoding import Decoder
from voicewell.session.transcript.events import CandidateWeighed, SpotWeighed, TranscriptEvent, WordDropped, WordsTaken
from voicewell.session.transcript.who_said_it import Merged, Moved, WhoSaidIt
from voicewell.session.transcript.word_scorer import HeardWord, Spot, WordScorerNumbers, spots_of, surest
from voicewell.session.watcher import Watcher
from voicewell.shared.languages import BORROWED_SCRIPTS, LANGUAGES


class FinalWord(NamedTuple):
    word: Word
    voice: int

    @property
    def start(self) -> float:
        return self.word.start


class Picked(NamedTuple):
    final: list[FinalWord]
    partial: dict[int, list[Word]]


class _FinalSpot(NamedTuple):
    start: float
    end: float
    phone: str
    pick: int


class Words:
    def __init__(
        self,
        decoder: Decoder,
        scorer: WordScorerNumbers,
        who: WhoSaidIt,
        *,
        line_pause_seconds: float,
        watcher: Watcher[TranscriptEvent],
    ) -> None:
        self._decoder = decoder
        self._line_pause_seconds = line_pause_seconds
        self._scorer = scorer
        self._who = who
        self._watcher = watcher
        self._heard: dict[HeardWord, int] = {}
        self._picks = 0
        self._phones: set[str] = set()
        self._latest = Beat(0)
        self._final_spots: dict[int, list[_FinalSpot]] = defaultdict(list)
        self._longest_spot = 0.0

    def take(self, heard_beat: HeardBeat, source_languages: frozenset[str]) -> Picked:
        self._latest = max(self._latest, heard_beat.beat)
        for heard in heard_beat.heard:
            self._phones.add(heard.phone)
            words = self._words_of(heard, heard_beat.beat, source_languages)
            self._heard.update(dict.fromkeys(words, self._picks))
        return self._pick(heard_beat.beat)

    def heard_to_the_end(self, phone: str) -> Picked:
        self._phones.discard(phone)
        return self._pick(self._latest)

    @property
    def final_to(self) -> float:
        return self._latest.heard_to

    @property
    def heard_to(self) -> float:
        return self._latest.at if self._phones else math.inf

    def follow(self, change: Merged | Moved) -> None:
        match change:
            case Merged(merged, into):
                self._final_spots[into] += self._final_spots.pop(merged, [])
            case Moved(was, into):
                for spot in self._final_spots.pop(was, []):
                    goes_on = into if change.took(spot.phone, spot.start, end=spot.end) else was
                    self._final_spots[goes_on].append(spot)
        self._final_spots[change.into].sort()

    def _pick(self, beat: Beat) -> Picked:
        picked = Picked([], {})
        taken: list[HeardWord] = []
        final_to = self.final_to if self._phones else math.inf
        for voice, row in self._rows().items():
            for spot in spots_of(row):
                late_for = self._final_already(voice, spot)
                if spot.end >= final_to or self._heard_again(spot, beat):
                    if late_for is None and (shown := self._shown(spot)) is not None:
                        picked.partial.setdefault(voice, []).append(_word(shown, beat))
                    continue
                self._let_go_of(spot)
                if late_for is not None:
                    self._tell_dropped(spot, late_for)
                    continue
                taken += spot.heard
                if (shown := self._made_final(voice, spot)) is not None:
                    picked.final.append(FinalWord(_word(shown, beat), voice))
        self._picks += 1
        if taken:
            self._watcher.saw(WordsTaken(tuple(taken)))
        picked.final.sort(key=lambda final: final.start)
        return picked

    def _heard_again(self, spot: Spot, beat: Beat) -> bool:
        return spot.end >= beat.heard_to and any(
            word.grid_run == beat.number and word.phone in self._phones for word in spot.heard
        )

    def _rows(self) -> dict[int, list[HeardWord]]:
        rows: dict[int, list[HeardWord]] = defaultdict(list)
        for word in self._heard:
            if (voice := self._who.voice_of(word.phone, word.start, end=word.end)) is not None:
                rows[voice].append(word)
        return rows

    def _shown(self, spot: Spot) -> HeardWord | None:
        spelling = self._scorer.shown(spot).spelling
        return None if spelling is None else surest(word for word in spot.heard if word.spelling == spelling)

    def _tell_weighed(self, spot: Spot, shown: HeardWord | None) -> None:
        weighed = [
            CandidateWeighed(candidate.spelling, chance)
            for candidate, chance in zip(spot.candidates, self._scorer.chances(spot), strict=True)
        ]
        likeliest_first = tuple(sorted(weighed, key=lambda candidate: -candidate.chance))
        phone = (shown or surest(spot.heard)).phone
        self._watcher.saw(SpotWeighed(phone, spot.start, spot.end, likeliest_first))
        if shown is not None:
            self._who.tell_whose(shown)

    def _let_go_of(self, spot: Spot) -> None:
        for heard in spot.heard:
            del self._heard[heard]

    def _tell_dropped(self, spot: Spot, late_for: _FinalSpot) -> None:
        self._watcher.saw(
            WordDropped(surest(spot.heard), spot.start, spot.end, late_for.start, late_for.end, late_for.phone)
        )

    def _made_final(self, voice: int, spot: Spot) -> HeardWord | None:
        made = _FinalSpot(spot.start, spot.end, surest(spot.heard).phone, self._picks)
        bisect.insort(self._final_spots[voice], made)
        self._longest_spot = max(self._longest_spot, spot.end - spot.start)
        shown = self._shown(spot)
        if self._watcher.keeps:
            self._tell_weighed(spot, shown)
        return shown

    def _final_already(self, voice: int, spot: Spot) -> _FinalSpot | None:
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
        in_their_scripts = _written_in(source_languages)
        return [
            HeardWord(heard.phone, beat.number, word.text, word.start, word.end, word.sureness)
            for word in self._decoder.words(
                heard.guesses, lambda spelling: in_their_scripts.fullmatch(spelling) is not None
            )
        ]


def _word(shown: HeardWord, beat: Beat) -> Word:
    return Word(shown.spelling, shown.start, shown.end, beat.at, shown.phone)


@cache
def _written_in(source_languages: frozenset[str]) -> regex.Pattern[str]:
    scripts = {"Zyyy", "Zinh"}
    for code in source_languages:
        scripts.update(LANGUAGES[code].scripts, BORROWED_SCRIPTS.get(code, ()))
    return regex.compile("[" + "".join(rf"\p{{sc={script}}}" for script in sorted(scripts)) + "]*")
