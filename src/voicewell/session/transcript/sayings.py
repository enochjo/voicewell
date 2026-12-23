"""What the Transcript says of itself to the Trace: each key moment, in the Trace's words."""

from collections.abc import Callable, Mapping, Sequence

from voicewell.session.trace import (
    CandidateWeighed,
    DriftFlag,
    HeardWord,
    LocalSpeakerAsked,
    Recorder,
    Saying,
    SpotWeighed,
    TurnGivenToVoice,
    WordsTaken,
)
from voicewell.session.transcript.changes import SavedLine, Word
from voicewell.session.transcript.local_speakers import LocalSpeaker, Stretch
from voicewell.session.transcript.voices import Answer
from voicewell.session.transcript.word_scorer import Kind, Spot, surest

# What Phones call a voice.
type Called = Callable[[int], str]


class Sayings:
    """Says each moment to `recorder` as it happens. Nothing said costs anything while it keeps nothing; a caller asks
    `keeps` only before work of its own done just to say something."""

    def __init__(self, recorder: Recorder) -> None:
        self._recorder = recorder
        self.keeps = recorder.keeps
        # How many of each Local speaker's Turns were said to be given to its voice.
        self._given: dict[LocalSpeaker, int] = {}
        # The words each Phone heard at a beat of each Live line, each whether final, until said.
        self._fed: dict[tuple[str, int], list[tuple[Word, bool]]] = {}

    def turn_found(self, local: LocalSpeaker, turn: Stretch) -> None:
        """`turn` of `local` ended."""
        if self.keeps:
            start, end = turn
            said = f"The Diarizer marked a turn from {start:.1f} s to {end:.1f} s."
            self._recorder.said(Saying("Who said it", local.phone, "turn found", said))

    def asked(self, locals_: Sequence[LocalSpeaker]) -> None:
        """The Voice decision is about to be asked of `locals_`, every Local speaker so far."""
        if self.keeps:
            self._recorder.asked(
                tuple(
                    LocalSpeakerAsked(
                        local.phone, local.speaker, *local.stretches[-1], tuple(pooled.summed.tolist()), pooled.seconds
                    )
                    for local in locals_
                    for pooled in [local.pooled]
                )
            )

    def joined(self, local: LocalSpeaker, answer: Answer, called: Called) -> None:
        """`local` joined its first voice, by the Voice decision's `answer`."""
        if self.keeps:
            how = f"joined {_answered(answer, called)}"
            self._decided(local, answer, called, how, how, "the Voice decision found it", "")

    def moved(self, local: LocalSpeaker, was: int, answer: Answer, called: Called) -> None:
        """`local` moved from the voice `was`, by the Voice decision's `answer`."""
        if self.keeps:
            how = f"moved from {called(was)} to {_answered(answer, called)}"
            asked = "asked again as its speech grew, the Voice decision found it"
            self._decided(local, answer, called, how, f"{how}, with its earlier lines", asked, "now ")

    def _decided(
        self, local: LocalSpeaker, answer: Answer, called: Called, label: str, how: str, found: str, now: str
    ) -> None:
        seconds = sum(end - start for start, end in local.stretches)
        likely = "someone new" if answer.made else called(answer.voice)
        self._recorder.said(
            Saying(
                "Who said it",
                local.phone,
                f"Local speaker {local.speaker} {label}",
                f"Local speaker {local.speaker}, heard {seconds:.1f} s so far, {how}: {found} {answer.chance:.2f} "
                f"likely {likely}, {now}its likeliest answer.",
            )
        )

    def voices_merged(self, called: str, why: str) -> None:
        """Two voices were merged, as `called` says, because of `why`."""
        if self.keeps:
            self._recorder.said(Saying("Who said it", None, "voices merged", f"{called}: {why}."))

    def given(self, locals_: Sequence[LocalSpeaker], called: Called) -> None:
        """Every Turn of `locals_` is its Local speaker's voice's: says so of each not yet said to be."""
        if self.keeps:
            for local in locals_:
                self._given_to_voice(local, local.stretches[self._given.get(local, 0) :], called)
                self._given[local] = len(local.stretches)

    def given_again(self, local: LocalSpeaker, called: Called) -> None:
        """The Turns of `local` said to be given to a voice, and still remembered, are now its new voice's."""
        if self.keeps:
            forgotten = len(local.stretches) - len(local.remembered)
            self._given_to_voice(local, local.stretches[forgotten : self._given.get(local, 0)], called)

    def _given_to_voice(self, local: LocalSpeaker, turns: Sequence[Stretch], called: Called) -> None:
        assert local.voice is not None
        for start, end in turns:
            given = TurnGivenToVoice(start, end, called(local.voice))
            self._recorder.said(
                Saying(
                    "Who said it",
                    local.phone,
                    f"given to {given.voice}",
                    f"The turn from {start:.1f} s to {end:.1f} s was given to {given.voice}, as its Local speaker "
                    f"{local.speaker} was.",
                    given=given,
                )
            )

    def drifted(
        self, local: LocalSpeaker, recent: Stretch, sounds_like: str | None, chance: float, its_own: float
    ) -> None:
        """`local`'s speech over `recent` is likelier, by `chance`, to be the voice `sounds_like`, or no known one if
        None, than `its_own`."""
        if self.keeps:
            like = "no known voice" if sounds_like is None else sounds_like
            start, end = recent
            self._recorder.said(
                Saying(
                    "Who said it",
                    local.phone,
                    f"Local speaker {local.speaker} drifted",
                    f"Local speaker {local.speaker}'s speech from {start:.1f} s to {end:.1f} s sounds more like {like} "
                    f"than its own before it: the Voice decision found it {chance:.2f} likely {like}, against "
                    f"{its_own:.2f} its own. Only flagged: nothing was split or moved.",
                    drift=DriftFlag(start, end, sounds_like),
                )
            )

    def word_dropped(self, spot: Spot, start: float, end: float, phone: str) -> None:
        """`spot` was dropped unshown, as a spot of its voice from `start` to `end`, heard on `phone`, was final."""
        if self.keeps:
            word = surest(spot.heard)
            self._recorder.said(
                Saying(
                    "Hearing",
                    word.phone,
                    f"word dropped: {word.spelling}",
                    f'"{word.spelling}", heard from {spot.start:.1f} s to {spot.end:.1f} s, came after its voice\'s '
                    f"words from {start:.1f} s to {end:.1f} s, heard on {phone}, were final, so it was dropped: a saved "
                    "line never changes.",
                )
            )

    def word_weighed(self, spot: Spot, chances: Sequence[float], phone: str) -> None:
        """The word scorer made `spot` final, giving its candidates `chances`; what it showed is `phone`'s."""
        if self.keeps:
            weighed = sorted(zip(spot.candidates, chances, strict=True), key=lambda weighed: -weighed[1])
            candidates = tuple(
                CandidateWeighed(candidate.spelling if candidate.kind is Kind.WORD else None, chance)
                for candidate, chance in weighed
            )
            listed = ", ".join(
                f"{'nothing said here' if one.word is None else f'"{one.word}"'} ({one.chance:.0%})"
                for one in candidates
            )
            self._recorder.said(
                Saying(
                    "Hearing",
                    phone,
                    "nothing picked" if candidates[0].word is None else f"word picked: {candidates[0].word}",
                    f"The word scorer weighed what was said from {spot.start:.1f} s to {spot.end:.1f} s: {listed}.",
                    weighed=SpotWeighed(spot.start, spot.end, candidates),
                )
            )

    def word_went(self, heard: HeardWord, local: LocalSpeaker, chance: float | None) -> None:
        """`heard`, a word picked, went to `local`, given `chance` over it, or None as the one last heard there."""
        if self.keeps:
            why = (
                f"the Diarizer's likeliest over it, at a mean chance of {chance:.0%}"
                if chance is not None
                else "the one last heard there, as the Diarizer gave nobody a chance over it"
            )
            went = f"went to Local speaker {local.speaker}"
            self._recorder.said(
                Saying(
                    "Who said it",
                    heard.phone,
                    f'"{heard.spelling}" {went}',
                    f'"{heard.spelling}", heard from {heard.start:.1f} s to {heard.end:.1f} s, {went}, {why}, and so '
                    "to its voice.",
                )
            )

    def words_taken(self, words: Sequence[HeardWord]) -> None:
        """`words` were weighed at a beat, in the spots made final there."""
        if self.keeps and words:
            self._recorder.took(WordsTaken(tuple(words)))

    def line_fed(self, live_line: int, words: Sequence[Word], *, final: bool) -> None:
        """`words`, final or not, were heard of the Live line `live_line` at this beat."""
        if self.keeps:
            for word in words:
                self._fed.setdefault((word.phone, live_line), []).append((word, final))

    def lines_heard(self, lines: Mapping[int, Sequence[Word]]) -> None:
        """Says, for each Phone and Live line fed at this beat, the words it heard, labelled with the whole line's, by its
        id in `lines`, so a bar of a line's beats shows it growing."""
        fed, self._fed = self._fed, {}
        for (phone, live_line), words in fed.items():
            finals = " ".join(word.text for word, final in words if final)
            rest = " ".join(word.text for word, final in words if not final)
            heard = [
                part
                for part in (finals and f'"{finals}", now final', rest and f'"{rest}", which may still change')
                if part
            ]
            self._recorder.said(
                Saying(
                    "Hearing",
                    phone,
                    _text(lines[live_line]),
                    f"The Grid run at the beat at {words[0][0].final:.1f} s heard, for Live line {live_line}: "
                    f"{'; '.join(heard)}.",
                    live_line,
                )
            )

    def line_saved(self, line: SavedLine, why: str) -> None:
        """`line` was saved because of `why`."""
        if self.keeps:
            said = f'Live line {line.live_line}, "{_text(line.words)}", was saved: {why}.'
            self._recorder.said(Saying("Lines", line.words[-1].phone, "saved line", said))


def _answered(answer: Answer, called: Called) -> str:
    return "a new voice" if answer.made else called(answer.voice)


def _text(words: Sequence[Word]) -> str:
    return " ".join(word.text for word in words)
