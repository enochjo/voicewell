"""The Transcript: a session's Saved lines in order, each credited to a Voice, made from what Hearing hears
at each beat. What each person said is picked from every Phone's words, written in the Source languages' own scripts
and those they borrow where the speech model heard any, else in its likeliest."""

import bisect
import dataclasses
import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import NamedTuple

from voicewell import languages
from voicewell.hearing import Beat, Heard, HeardBeat, MissingAudio
from voicewell.trace import CandidateWeighed, HeardWord, Recorder, Saying, SpotWeighed, WordsTaken
from voicewell.settings import Config, WordsAndLines
from voicewell.transcript.learned_numbers import VOICE_DECISION, WORD_SCORER
from voicewell.transcript.lines import SavedLine, Word, words_of
from voicewell.transcript.turns import Phone, Turn
from voicewell.transcript.voice_decision import VoiceDecisionNumbers
from voicewell.transcript.voices import EnrolledVoice
from voicewell.transcript.who_said_it import Moved, OnMerge, OnMove, WhoSaidIt
from voicewell.transcript.word_scorer import (
    Candidate,
    Kind,
    Spot,
    WordScorerNumbers,
    spots_of,
)
from voicewell.transcript.word_statistics import WordStatistics, remembering_decoding

__all__ = [
    "Dials",
    "LiveLineHeard",
    "EnrolledVoice",
    "SavedLine",
    "Transcript",
    "TranscriptChange",
    "VoicesMerged",
    "VoiceDecisionNumbers",
    "Word",
    "remembering_decoding",
]


@dataclass(frozen=True)
class Dials:
    """The values the Transcript is made by. A session runs on those of the Config it starts with; only a played table
    may be given others, to try them. `voice_decision` joins Local speakers to Voices; `words_and_lines` pick words and
    cut lines."""

    voice_decision: VoiceDecisionNumbers
    words_and_lines: WordsAndLines
    word_scorer: WordScorerNumbers = WORD_SCORER

    @classmethod
    def of(cls, config: Config) -> "Dials":
        """The values a session playing `config` makes its Transcript by, with the shipped Coefficients."""
        return cls(VOICE_DECISION, config.words_and_lines)


@dataclass(frozen=True)
class LiveLineHeard:
    """One Live line as it is now. `id` counts from 0 in the order Live lines open; its `final` words are its Saved
    line's, and its `provisional` ones may still change. It runs from `said_at`, its first word or first talking heard,
    to `ends_at`, on the session's clock. With no words, someone is heard talking whose words aren't heard yet. `voice`
    is its Voice's number, or None while it has none: never shown, but Bubbles follow one person by it."""

    id: int
    final: tuple[Word, ...]
    provisional: tuple[str, ...]
    said_at: float
    voice: int | None
    ends_at: float


@dataclass(frozen=True)
class VoicesMerged:
    """Every Saved line saved before credited to the Voice numbered `was` is credited to the one numbered `voice` from
    now on, the two merged, `was` shown no more. Their words and edges are unchanged."""

    was: int
    voice: int


@dataclass(frozen=True)
class LinesMoved:
    """The Saved lines saved before of `lines`, by their Live lines' ids, credited to the Voice numbered `was`, are
    credited to the one numbered `voice` from now on, as a Local speaker moved with them. Their words and edges are
    unchanged."""

    was: int
    voice: int
    lines: frozenset[int]


type VoiceChange = VoicesMerged | LinesMoved


@dataclass(frozen=True)
class VoiceName:
    """The Voice numbered `voice` has the Voice name `name` from now on."""

    voice: int
    name: str


@dataclass(frozen=True)
class TranscriptChange:
    """What the Transcript changed at one beat, when a Phone was heard to the end, or when a voice was named. Each Saved
    line is saved once, replacing its Live line, and never changes after but for its voice. `live` holds each Live line
    that opened or changed, by id; `ended`, each that ended with no Saved line. `enrolled` holds each of the Group's
    Enrolled voices to keep that is new or changed; `forgotten`, the id of each to forget."""

    saved: tuple[SavedLine, ...]
    live: tuple[LiveLineHeard, ...]
    ended: tuple[int, ...]
    voices_changed: tuple[VoiceChange, ...]
    names: tuple[VoiceName, ...]
    enrolled: tuple[EnrolledVoice, ...]
    forgotten: tuple[str, ...]


class Transcript:
    """A session's Live and Saved lines, from the beats Hearing hands on, each answered with what it changed; Source
    languages are written like "eng_Latn". A word is final once every Grid run hearing it is heard, on every Phone still
    heard, and its speaker has a voice; one arriving where its voice's words are final already is dropped. A Saved
    line is one voice's final words, cut at a pause, the longest line length, Missing audio or another voice."""

    def __init__(
        self,
        source_languages: frozenset[str],
        dials: Dials,
        enrolled: tuple[EnrolledVoice, ...],
        recorder: Recorder,
    ) -> None:
        self._source_languages = source_languages
        self._recorder = recorder
        self._entries = dials.words_and_lines
        self._word_statistics = WordStatistics(self._entries)
        self._word_scorer = dials.word_scorer
        self._phones: dict[str, Phone] = {}
        # The only part of the Transcript asked about voices.
        self._who = WhoSaidIt(enrolled, recorder, self._phones, dials.voice_decision)
        # What was last given, so each change gives only what changed.
        self._names_given: dict[int, str] = {}
        self._enrolled_given = {voice.id: voice for voice in enrolled}
        # Each open line, by its Voice.
        self._lines: dict[int, _Line] = {}
        # Each Live line with no word final yet, by the Voice it is of, or by the turn it is of while that
        # has no voice yet; how many Live lines have opened; and each Live line as last given, by its id.
        self._pending: dict[int | Turn, _Pending] = {}
        self._live_opened = 0
        self._live_given: dict[int, LiveLineHeard] = {}
        # Every word heard in every Phone's Grid runs not yet picked from or dropped, with how many picks came before it
        # arrived; the last beat each Phone still heard was heard at, by name; and up to where every word is final.
        self._heard: dict[HeardWord, int] = {}
        self._picks = 0
        self._heard_at: dict[str, Beat] = {}
        self._final_to = -math.inf
        # Each spot made final, by the voice of its row, in order of start; and the longest of them, so those a spot
        # overlaps are found among the few starting just before it ends.
        self._final_spots: dict[int, list[_FinalSpot]] = defaultdict(list)
        self._longest_spot = 0.0
        # Each word in a row at the last beat, with its Phone's Local speaker it went to and the Diarizer's chance of
        # that Local speaker over it, None if it went there as the one last heard.
        self._whose: dict[HeardWord, tuple[int, float | None]] = {}
        # Each Saved line given, by its Live line's id: its voice's number now, and each word's Phone, start and end,
        # so a Local speaker that moves takes its lines.
        self._kept: dict[int, tuple[int, tuple[tuple[str, float, float], ...]]] = {}

    def heard_to_the_end(self, phone: str) -> TranscriptChange:
        """Makes final the words of `phone`, every Grid run of it heard, that no Phone still heard is to hear; saves the
        lines whose last word came from a Phone ended; ends its Live lines with no word final; answers what changed."""
        if self._recorder.keeps and phone in self._phones:
            # Each speaker's last turn ends with the Recording.
            self._said_turns_found(phone, [joined[-1] for joined in self._phones[phone].turns.values() if joined])
        saved: list[SavedLine] = []
        if (last := self._heard_at.pop(phone, None)) is not None:
            # With no Phone still heard, every word is final.
            final_to = max(self._final_to, min((at.heard_to for at in self._heard_at.values()), default=math.inf))
            if self._heard_at:
                self._final_to = final_to
            fed: dict[tuple[str, int], list[tuple[str, bool]]] = {}
            final, _ = self._picked(last, final_to)
            self._add_final(final, [], saved, fed)
            if self._recorder.keeps:
                self._said_heard(last, fed, saved)
        ended = [pending.id for pending in self._pending.values() if pending.phone == phone]
        self._pending = {one: pending for one, pending in self._pending.items() if pending.phone != phone}
        saved += self._save_where(lambda line: line.phone not in self._heard_at, lambda _: "the Recording's end")
        return self._change(saved, ended)

    def take(self, heard_beat: HeardBeat) -> TranscriptChange:
        """Takes a beat as Hearing hands it on, and answers with what it changed there."""
        saved: list[SavedLine] = []
        beat = heard_beat.beat
        keeps = self._recorder.keeps
        for heard in heard_beat.heard:
            phone = self._phone(heard.phone)
            ended_turns = phone.add_turns(heard.turns)
            phone.add_chances(heard.chances)
            if keeps:
                self._said_turns_found(heard.phone, ended_turns)
            self._heard_at[heard.phone] = beat
        self._heard |= {word: self._picks for heard in heard_beat.heard for word in self._words(heard, beat)}
        self._final_to = max(self._final_to, min((at.heard_to for at in self._heard_at.values()), default=-math.inf))
        # The Live lines with no word final that end at the beat.
        ended: list[int] = []
        voices_changed: list[VoiceChange] = []
        # Turns are credited before the words are picked, so each word goes to its Local speaker's voice's row.
        for turn, credited in self._who.credit_beat(
            heard_beat.heard,
            self._on_move(saved, ended, voices_changed),
            self._on_merge(saved, ended, voices_changed),
        ):
            self._credited(turn, credited, ended)
        # The words each Phone heard at the beat that fed a Live line, by Phone and Live line, each whether final.
        fed: dict[tuple[str, int], list[tuple[str, bool]]] = {}
        final, provisional = self._picked(beat, self._final_to)
        self._add_final(final, [gap for gap in heard_beat.missing if gap.start < beat.middle_to], saved, fed)
        # A Phone heard to the end gave its last words while another was still to hear them.
        saved += self._save_where(lambda line: line.phone not in self._heard_at, lambda _: "the Recording's end")
        heard_here = {heard.phone for heard in heard_beat.heard}
        pause = self._entries.line_pause_seconds
        saved += self._save_where(
            lambda line: line.phone in heard_here and beat.heard_to - line.words[-1].end >= pause,
            lambda _: f"a pause after its last word, at least the pause of {pause} s",
        )
        ended += self._hear_live_lines(beat, heard_beat.heard, provisional, fed)
        if keeps:
            self._said_heard(beat, fed, saved)
        return self._change(saved, ended, voices_changed)

    def _add_final(
        self,
        final: Sequence["_Final"],
        missing: Sequence[MissingAudio],
        saved: list[SavedLine],
        fed: dict[tuple[str, int], list[tuple[str, bool]]],
    ) -> None:
        """Adds each word `final` now to its voice's open line, in the order said, saving to `saved` each line it or
        `missing` cuts, and noting in `fed` each word's Live line."""
        heard_in_order: list[_Final | MissingAudio] = [*final, *missing]
        for final_or_gap in sorted(heard_in_order, key=lambda final_or_gap: final_or_gap.start):
            match final_or_gap:
                case MissingAudio(phone=missing_from):
                    saved += self._save_where(lambda line: line.phone == missing_from, lambda _: "Missing audio")
                case _Final(word, voice):
                    saved += self._save_where(
                        lambda line: line.phone == word.phone and line.voice != voice, lambda _: "a change of speaker"
                    )
                    saved += self._save_where(
                        lambda line: line.voice == voice and line.cut_before(word), lambda line: line.cut_reason(word)
                    )
                    self._who.number(voice)
                    if voice not in self._lines:
                        self._lines[voice] = _Line(self._entries, voice, self._live_line_of(voice))
                    self._lines[voice].words.append(word)
                    if self._recorder.keeps:
                        fed.setdefault((word.phone, self._lines[voice].live), []).append((word.text, True))

    def hear_in(self, source_languages: frozenset[str]) -> None:
        """From the next beat on, the session's Source languages are `source_languages`; words already heard stay."""
        self._source_languages = source_languages

    def name(self, voice: int, name: str) -> TranscriptChange:
        """Gives the Voice numbered `voice` the Voice name `name`, and answers with what it changed. A number
        no voice has now, such as one just merged into another, names nobody."""
        saved: list[SavedLine] = []
        ended: list[int] = []
        voices_changed: list[VoiceChange] = []
        self._who.name(voice, name, self._on_merge(saved, ended, voices_changed))
        return self._change(saved, ended, voices_changed)

    def changed_elsewhere(self, voice_id: str, voice: EnrolledVoice | None) -> TranscriptChange:
        """Follows a change made elsewhere to the Group's Enrolled voice whose id is `voice_id`, now `voice`, or
        forgotten if None, and answers with what it changed here: never that change itself."""
        self._who.changed_elsewhere(voice_id, voice)
        if voice is None:
            self._enrolled_given.pop(voice_id, None)
        else:
            self._enrolled_given[voice_id] = voice
        return self._change([], [])

    def _picked(self, beat: Beat, final_to: float) -> tuple[list["_Final"], dict["int | Turn", list[Word]]]:
        """What is shown at `beat`: each word final before `final_to`, with its voice, in the order said, unless it came
        after its voice's words there were final; and each row's words that may still change, all of a voiceless one."""
        rows = self._rows()
        final: list[_Final] = []
        provisional: dict[int | Turn, list[Word]] = {}
        picked_from: set[HeardWord] = set()
        weighed: list[HeardWord] = []
        made_final: list[tuple[int, Spot]] = []
        for one, row in rows.items():
            for spot in spots_of(row):
                is_final = spot.end < final_to and isinstance(one, int)
                saved_over = self._final_over(one, spot) if isinstance(one, int) else None
                word = _word(spot, self._word_scorer.shown(spot), beat.at)
                if not is_final:
                    if word is not None and saved_over is None:
                        provisional.setdefault(one, []).append(word)
                    continue
                assert isinstance(one, int)
                picked_from.update(spot.heard)
                if saved_over is not None:
                    if self._recorder.keeps:
                        self._said_dropped(spot, saved_over)
                    continue
                made_final.append((one, spot))
                weighed += spot.heard
                if self._recorder.keeps:
                    self._said_weighed(spot, word)
                if word is not None:
                    final.append(_Final(word, one))
                    if self._recorder.keeps:
                        self._said_went(word, spot)
        for one, spot in made_final:
            self._final_spot(one, spot)
        self._heard = {heard: came for heard, came in self._heard.items() if heard not in picked_from}
        self._picks += 1
        if self._recorder.keeps and weighed:
            self._recorder.took(WordsTaken(tuple(weighed)))
        return sorted(final, key=lambda one: one.start), provisional

    def _final_spot(self, voice: int, spot: Spot) -> None:
        """Notes `spot`, of `voice`'s row, made final at this pick."""
        made = _FinalSpot(spot.start, spot.end, _surest(spot.heard).phone, self._picks)
        bisect.insort(self._final_spots[voice], made)
        self._longest_spot = max(self._longest_spot, spot.end - spot.start)

    def _final_over(self, voice: int, spot: Spot) -> "_FinalSpot | None":
        """A spot of `voice`'s row that `spot` overlaps, made final before any of `spot`'s words arrived, if any."""
        arrived = min(self._heard[heard] for heard in spot.heard)
        made = self._final_spots[voice]
        place = bisect.bisect_left(made, spot.end, key=lambda made_spot: made_spot.start)
        while place > 0 and (made_spot := made[place - 1]).start > spot.start - self._longest_spot:
            if made_spot.end > spot.start and made_spot.pick < arrived:
                return made_spot
            place -= 1
        return None

    def _rows(self) -> dict["int | Turn", list[HeardWord]]:
        """Each row of words not yet picked from, by its voice, or by its turn while that has no voice: each word's, by
        its Phone's likeliest Local speaker over it, through that one's turn nearest it."""
        self._whose = {}
        rows: dict[int | Turn, list[HeardWord]] = defaultdict(list)
        for word in self._heard:
            phone = self._phones[word.phone]
            if (whose := phone.speaker_of(word.start, word.end)) is None:
                continue
            self._whose[word] = whose
            turn = phone.turn_of(whose[0], word.start, word.end)
            rows[turn.voice if turn.voice is not None else turn].append(word)
        return rows

    def _on_merge(self, saved: list[SavedLine], ended: list[int], changed: list[VoiceChange]) -> OnMerge:
        """Carries each merge of two voices to the lines: the merged voice's lines go on as the other's, `saved` and
        `changed` give the voice each is now, and `ended` gains a Live line that ends as the other voice has its own."""

        def merged_into(merged: int, into: int, was: int | None, now: int | None) -> None:
            self._final_spots[into] = sorted(self._final_spots[into] + self._final_spots.pop(merged, []))
            if (line := self._lines.pop(merged, None)) is not None:
                if into in self._lines:
                    assert was is not None, "a voice with an open line is numbered"
                    saved.append(SavedLine(was, tuple(line.words), line.live))
                    if self._recorder.keeps:
                        self._said_saved(line, "its voice was merged into another that was talking")
                else:
                    line.voice = into
                    self._lines[into] = line
            if (pending := self._pending.pop(merged, None)) is not None:
                if into in self._pending or into in self._lines:
                    ended.append(pending.id)
                else:
                    self._pending[into] = pending
            if was is None or now is None:
                return
            self._kept = {live: (now if voice == was else voice, words) for live, (voice, words) in self._kept.items()}
            saved[:] = [dataclasses.replace(line, voice=now) if line.voice == was else line for line in saved]
            changed[:] = [
                dataclasses.replace(change, voice=now) if change.voice == was else change for change in changed
            ]
            changed.append(VoicesMerged(was, now))

        return merged_into

    def _on_move(self, saved: list[SavedLine], ended: list[int], changed: list[VoiceChange]) -> OnMove:
        """Carries each move of a Local speaker to the lines: each mostly its own, its open one saved first, goes on as
        the other voice's, `saved` and `changed` saying so, and its Live line too, unless it ends, in `ended`."""

        def moved(its: Moved, was: int, into: int) -> None:
            spots = self._final_spots[was]
            self._final_spots[was] = [spot for spot in spots if not its.said(spot.phone, spot.start, spot.end)]
            self._final_spots[into] = sorted(
                self._final_spots[into] + [spot for spot in spots if its.said(spot.phone, spot.start, spot.end)]
            )
            if (pending := self._pending.get(was)) is not None and its.said(
                pending.phone, pending.said_at, pending.said_at
            ):
                del self._pending[was]
                if into in self._pending or into in self._lines:
                    ended.append(pending.id)
                else:
                    self._pending[into] = pending
            number = self._who.number_of(was)
            if number is None:
                return
            if (line := self._lines.get(was)) is not None and _mostly(
                its, [(w.phone, w.start, w.end) for w in line.words]
            ):
                saved.extend(self._save_where(lambda open_line: open_line is line, lambda _: "its Local speaker moved"))
            lines = {live for live, (voice, words) in self._kept.items() if voice == number and _mostly(its, words)} | {
                one.live_line for one in saved if one.voice == number and _mostly(its, _spans(one))
            }
            if not lines:
                return
            now = self._who.number(into)
            self._kept |= {live: (now, self._kept[live][1]) for live in lines if live in self._kept}
            saved[:] = [dataclasses.replace(one, voice=now) if one.live_line in lines else one for one in saved]
            changed.append(LinesMoved(number, now, frozenset(lines)))

        return moved

    def _credited(self, turn: "Turn", voice: int, ended: list[int]) -> None:
        """`turn` was credited to `voice`: a Live line opened for the turn's words is its voice's now, unless its voice
        has one; then it ends, and `ended` gains it."""
        if (pending := self._pending.pop(turn, None)) is not None:
            if voice in self._pending:
                ended.append(pending.id)
            else:
                self._pending[voice] = pending

    def _said_turns_found(self, phone: str, turns: Sequence["Turn"]) -> None:
        for turn in turns:
            self._recorder.said(
                Saying(
                    "Who said it",
                    phone,
                    "turn found",
                    f"The Diarizer marked a turn from {turn.start:.1f} s to {turn.end:.1f} s.",
                )
            )

    def _said_dropped(self, spot: Spot, saved_over: "_FinalSpot") -> None:
        """Says `spot` was dropped unshown, as `saved_over`, a spot of its row already final, covers some of it."""
        surest = _surest(spot.heard)
        start, end, phone, _ = saved_over
        self._recorder.said(
            Saying(
                "Hearing",
                surest.phone,
                f"word dropped: {surest.spelling}",
                f'"{surest.spelling}", heard from {spot.start:.1f} s to {spot.end:.1f} s, came after its voice\'s '
                f"words from {start:.1f} s to {end:.1f} s, heard on {phone}, were final, so it was dropped: a saved "
                "line never changes.",
            )
        )

    def _said_weighed(self, spot: Spot, word: Word | None) -> None:
        """Says the word scorer made `spot` final, showing `word`, None for nothing, with every candidate's chance."""
        weighed = sorted(
            zip(spot.candidates, self._word_scorer.chances(spot), strict=True), key=lambda weighed: -weighed[1]
        )
        candidates = tuple(
            CandidateWeighed(candidate.spelling if candidate.kind is Kind.WORD else None, chance)
            for candidate, chance in weighed
        )
        listed = ", ".join(f"{_said(one.word)} ({one.chance:.0%})" for one in candidates)
        phone = word.phone if word is not None else _surest(spot.heard).phone
        self._recorder.said(
            Saying(
                "Hearing",
                phone,
                "nothing picked" if candidates[0].word is None else f"word picked: {candidates[0].word}",
                f"The word scorer weighed what was said from {spot.start:.1f} s to {spot.end:.1f} s: {listed}.",
                weighed=SpotWeighed(spot.start, spot.end, candidates),
            )
        )

    def _said_went(self, word: Word, spot: Spot) -> None:
        """Says which of its Phone's Local speakers `word`, picked at `spot`, went to, and why."""
        mine = [heard for heard in spot.heard if heard.phone == word.phone and heard in self._whose]
        heard = min(mine, key=lambda heard: abs(heard.start - word.start) + abs(heard.end - word.end))
        speaker, chance = self._whose[heard]
        why = (
            f"the Diarizer's likeliest over it, at a mean chance of {chance:.0%}"
            if chance is not None
            else "the one last heard there, as the Diarizer gave nobody a chance over it"
        )
        self._recorder.said(
            Saying(
                "Who said it",
                word.phone,
                f'"{word.text}" went to Local speaker {speaker}',
                f'"{word.text}", heard from {heard.start:.1f} s to {heard.end:.1f} s, went to Local speaker {speaker}, '
                f"{why}, and so to its voice.",
            )
        )

    def _live_line_of(self, voice: int) -> int:
        """The id of the Live line `voice`'s next open line is: the one opened for it with no word final yet, or a
        new one."""
        pending = self._pending.pop(voice, None)
        return pending.id if pending is not None else self._open_live_line()

    def _open_live_line(self) -> int:
        self._live_opened += 1
        return self._live_opened - 1

    def _hear_live_lines(
        self,
        beat: Beat,
        heard: Sequence[Heard],
        provisional: Mapping["int | Turn", Sequence[Word]],
        fed: dict[tuple[str, int], list[tuple[str, bool]]],
    ) -> list[int]:
        """Shows on each Live line its words at `beat` that may still change, opens one with no words for anyone heard
        talking without words, and gives the ids of Live lines with no word final that end, heard here with nothing."""
        # When each one heard talking past a Phone's own stretch, with no words, is heard from, and where.
        talking: dict[int | Turn, tuple[float, str]] = {}
        for heard_phone in heard:
            for turn in self._phones[heard_phone.phone].turns_between(beat.middle_to, beat.at):
                talking.setdefault(
                    turn.voice if turn.voice is not None else turn, (max(turn.start, beat.middle_to), heard_phone.phone)
                )
        heard_here = {heard_phone.phone for heard_phone in heard}
        for line in self._lines.values():
            if line.phone in heard_here:
                line.provisional = ()
        still_heard: set[int | Turn] = set()
        for one in sorted(
            {*provisional, *talking},
            key=lambda one: provisional[one][0].start if one in provisional else talking[one][0],
        ):
            heard_words = provisional.get(one, [])
            open_line = self._lines.get(one) if isinstance(one, int) else None
            if open_line is not None and not (heard_words and open_line.cut_before(heard_words[0])):
                open_line.provisional = tuple(heard_words)
                if self._recorder.keeps:
                    for word in heard_words:
                        fed.setdefault((word.phone, open_line.live), []).append((word.text, False))
                continue
            said_at, phone = (heard_words[0].start, heard_words[0].phone) if heard_words else talking[one]
            live = self._pending[one].id if one in self._pending else self._open_live_line()
            if self._recorder.keeps:
                for word in heard_words:
                    fed.setdefault((word.phone, live), []).append((word.text, False))
            self._pending[one] = _Pending(live, said_at, phone, tuple(heard_words))
            still_heard.add(one)
        return [
            self._pending.pop(one).id
            for one, pending in list(self._pending.items())
            if pending.phone in heard_here and one not in still_heard
        ]

    def _change(
        self,
        saved: list[SavedLine],
        ended: Sequence[int],
        voices_changed: Sequence[VoiceChange] = (),
    ) -> TranscriptChange:
        """What changed since last given: `saved`, `ended` and `voices_changed`, with every Live line, Voice name and
        the Group's Enrolled voices that changed."""
        for line in saved:
            self._live_given.pop(line.live_line, None)
            self._kept[line.live_line] = (line.voice, _spans(line))
        for live_line in ended:
            self._live_given.pop(live_line, None)
        now = [
            LiveLineHeard(
                line.live,
                tuple(line.words),
                tuple(word.text for word in line.provisional),
                line.words[0].start,
                self._number_of(line.voice),
                (line.provisional or line.words)[-1].end,
            )
            for line in self._lines.values()
        ] + [
            LiveLineHeard(
                pending.id,
                (),
                tuple(word.text for word in pending.provisional),
                pending.said_at,
                self._who.number_of(one) if isinstance(one, int) else None,
                pending.provisional[-1].end if pending.provisional else pending.said_at,
            )
            for one, pending in self._pending.items()
        ]
        changed = [live for live in now if self._live_given.get(live.id) != live]
        for live in changed:
            self._live_given[live.id] = live
        names = self._who.names()
        renamed = [VoiceName(voice, name) for voice, name in names.items() if self._names_given.get(voice) != name]
        self._names_given = names
        enrolled = {voice.id: voice for voice in self._who.enrolled()}
        given = self._enrolled_given
        self._enrolled_given = enrolled
        return TranscriptChange(
            tuple(sorted(saved, key=lambda line: line.words[0].start)),
            tuple(sorted(changed, key=lambda live: live.id)),
            tuple(ended),
            tuple(voices_changed),
            tuple(renamed),
            tuple(voice for voice_id, voice in enrolled.items() if given.get(voice_id) != voice),
            tuple(voice_id for voice_id in given if voice_id not in enrolled),
        )

    def _number_of(self, voice: int) -> int:
        """The number of `voice`, one a word is kept for."""
        number = self._who.number_of(voice)
        assert number is not None, "a voice a word is kept for is numbered"
        return number

    def _phone(self, name: str) -> "Phone":
        return self._phones.setdefault(name, Phone(self._entries))

    def _words(self, heard: Heard, beat: Beat) -> list[HeardWord]:
        """The words `heard`'s Phone heard in its Grid run at `beat`, in the Source languages' scripts where it heard any,
        else in its likeliest."""
        return [
            HeardWord(heard.phone, beat.number, word.text, word.start, word.end, word.sureness)
            for word in self._word_statistics.words(heard.guesses, self._in_source_scripts, self._word_list())
        ]

    def _in_source_scripts(self, spelling: str) -> bool:
        return languages.in_their_scripts(spelling, self._source_languages)

    def _word_list(self) -> str | None:
        """The word list decoding leans on: one only where every Source language names the same, as a list of one
        language's words would push the others' words out."""
        named = {languages.word_list(code) for code in self._source_languages}
        return named.pop() if len(named) == 1 else None

    def _save_where(self, cut: Callable[["_Line"], bool], why: Callable[["_Line"], str]) -> list[SavedLine]:
        """Saves every open line `cut` holds true for, and gives them; `why` says why a line was cut, asked only if the
        Recorder keeps moments."""
        saved = []
        for line in [line for line in self._lines.values() if cut(line)]:
            saved.append(SavedLine(self._number_of(line.voice), tuple(line.words), line.live))
            del self._lines[line.voice]
            if self._recorder.keeps:
                self._said_saved(line, why(line))
        return saved

    def _said_heard(
        self, beat: Beat, fed: dict[tuple[str, int], list[tuple[str, bool]]], saved: Sequence[SavedLine]
    ) -> None:
        """Says, for each Phone and Live line in `fed`, the words it heard of the line at `beat`, labelled with the
        whole line as it is now, so a bar of a line's beats shows it growing."""
        lines = {line.live: [word.text for word in (*line.words, *line.provisional)] for line in self._lines.values()}
        lines |= {pending.id: [word.text for word in pending.provisional] for pending in self._pending.values()}
        lines |= {line.live_line: [word.text for word in line.words] for line in saved}
        for (phone, live), words in fed.items():
            finals = " ".join(text for text, final in words if final)
            rest = " ".join(text for text, final in words if not final)
            self._recorder.said(
                Saying(
                    "Hearing",
                    phone,
                    " ".join(lines.get(live) or [text for text, _ in words]),
                    f"The Grid run at the beat at {beat.at:.1f} s heard, for Live line {live}: "
                    + "; ".join(
                        part
                        for part in (finals and f'"{finals}", now final', rest and f'"{rest}", which may still change')
                        if part
                    )
                    + ".",
                    live,
                )
            )

    def _said_saved(self, line: "_Line", why: str) -> None:
        said = f'Live line {line.live}, "{words_of(line.words)}", was saved: {why}.'
        self._recorder.said(Saying("Lines", line.phone, "saved line", said))


def _spans(line: SavedLine) -> tuple[tuple[str, float, float], ...]:
    """Each of `line`'s words' Phone, start and end."""
    return tuple((word.phone, word.start, word.end) for word in line.words)


def _mostly(its: Moved, words: Sequence[tuple[str, float, float]]) -> bool:
    """Whether most of `words`, each a Phone, start and end, are a moved Local speaker's, as `its` says."""
    return 2 * sum(its.said(phone, start, end) for phone, start, end in words) > len(words)


def _word(spot: Spot, shown: Candidate, final: float) -> Word | None:
    """The word `shown` at `spot`, final at `final` on the session's clock and taken from the Phone surest of it, or
    None for nothing said here."""
    match shown.kind:
        case Kind.NOTHING:
            return None
        case Kind.WORD:
            heard = _surest(word for word in spot.heard if word.spelling == shown.spelling)
            return Word(shown.spelling, heard.start, heard.end, final, heard.phone)


def _surest(heard: Iterable[HeardWord]) -> HeardWord:
    """Of `heard`, the word the speech model was surest of."""
    return max(heard, key=lambda word: word.sureness)


def _said(word: str | None) -> str:
    """A candidate's `word`, None for nothing said here, in a sentence of the Trace."""
    return "nothing said here" if word is None else f'"{word}"'


class _FinalSpot(NamedTuple):
    """A spot made final: from `start` to `end`, its surest word heard on the Phone named `phone`, at the pick
    counted from 0, `pick`."""

    start: float
    end: float
    phone: str
    pick: int


class _Final(NamedTuple):
    """A word picked at a spot final now, and the Voice of its row."""

    word: Word
    voice: int

    @property
    def start(self) -> float:
        return self.word.start


@dataclass
class _Line:
    """One Voice's open line, which is its Live line `live`: its words so far, in the order said, all final;
    and the words heard after them that may still change. It is cut as the Config's `entries` say."""

    entries: WordsAndLines
    voice: int
    live: int
    words: list[Word] = field(default_factory=list)
    provisional: tuple[Word, ...] = ()

    @property
    def phone(self) -> str:
        """The Phone its last word was taken from."""
        return self.words[-1].phone

    def cut_before(self, word: Word) -> bool:
        """Whether the line ends before its voice's next word, `word`: after a pause, past the longest line length, or
        where a word picked later was said before the line's last."""
        last = self.words[-1]
        return (
            word.start - last.end >= self.entries.line_pause_seconds
            or word.end - self.words[0].start > self.entries.longest_line_seconds
            or word.start < last.start
        )

    def cut_reason(self, word: Word) -> str:
        """Why the line ends before `word`, one it is `cut_before`, in plain words, for the Trace."""
        least, longest = self.entries.line_pause_seconds, self.entries.longest_line_seconds
        if (pause := word.start - self.words[-1].end) >= least:
            return f"a pause of {pause:.1f} s before the next word, at least the pause of {least} s"
        if (length := word.end - self.words[0].start) > longest:
            return f"the next word would make it {length:.1f} s long, past the longest line length {longest} s"
        return "a word picked later was said before its last"


@dataclass(frozen=True)
class _Pending:
    """A Live line `id` with no word final yet, said from `said_at`, heard on the Phone named `phone`: the words heard
    of it so far, which may still change, or none while its person is only heard talking."""

    id: int
    said_at: float
    phone: str
    provisional: tuple[Word, ...]
