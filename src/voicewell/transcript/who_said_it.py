"""Who said it: every rule about which Voice each Local speaker is, and so each Turn, word and Saved line, in one
place, so the rest of the Transcript asks only it about voices."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from voicewell.hearing import Heard
from voicewell.trace import DriftFlag, LocalSpeakerAsked, TurnGivenToVoice, Recorder, Saying
from voicewell.transcript.local_speakers import LocalSpeaker
from voicewell.transcript.turns import Phone, Turn, apart
from voicewell.transcript.voice_decision import VoiceDecisionNumbers, to_ask
from voicewell.transcript.voices import Answer, EnrolledVoice, Voices

__all__ = ["WhoSaidIt"]

# How far back a Local speaker's recent speech reaches, watched for drift: the 30 s stretches the Test set was found
# free of drift over (docs/research/trusting-each-phones-local-speakers.md).
RECENT_SECONDS = 30.0

# Told of each merge, in the order merged: the voice merged, the one it was merged into, the merged voice's number or
# None, and the number its Saved lines take from now on, or None if they keep theirs.
OnMerge = Callable[[int, int, int | None, int | None], None]
# Told of each move of a Local speaker from a voice that keeps others, in the order moved: what of the voice moved, the
# voice it moved from, and the one it moved into.
OnMove = Callable[["Moved", int, int], None]


class WhoSaidIt:
    """Who said each turn and line of a session: each Phone's Local speakers, each in its likeliest Voice by the Voice
    decision `decision`, asked again whenever its pooled speech changes; the Group's Enrolled voices are Voices from the
    start. A voice is numbered, so shown, once a word is kept for it. A Voice name given to two voices merges them, as
    does a voice's last Local speaker moving into another. While the Trace keeps, drift is flagged, never acted on."""

    def __init__(
        self,
        enrolled: tuple[EnrolledVoice, ...],
        recorder: Recorder,
        phones: Mapping[str, Phone],
        decision: VoiceDecisionNumbers,
    ) -> None:
        self._recorder = recorder
        self._phones = phones
        self._decision = decision
        # Every Voice a Local speaker joins, and each voice's number once a word is kept for it.
        self._voices = Voices(enrolled)
        self._numbers: dict[int, int] = {}
        # Every Local speaker heard, by its Phone's name and its Diarizer speaker there, in the order first heard.
        self._locals: dict[tuple[str, int], LocalSpeaker] = {}
        # The seconds of speech each Local speaker held when the Voice decision was last asked of it.
        self._asked: dict[LocalSpeaker, float] = {}
        # Whether each Local speaker's recent speech sounded unlike its own when last asked, while the Trace keeps.
        self._drifting: dict[LocalSpeaker, bool] = {}

    def number(self, voice: int) -> int:
        """`voice`'s number, numbering it next if it has none: a word is kept for it."""
        return self._numbers.setdefault(voice, max(self._numbers.values(), default=0) + 1)

    def number_of(self, voice: int) -> int | None:
        """`voice`'s number, or None while no word is kept for it."""
        return self._numbers.get(voice)

    def credit_beat(self, heard: Sequence[Heard], on_move: OnMove, on_merge: OnMerge) -> list[tuple[Turn, int]]:
        """Hears `heard`'s Turns, puts each Local speaker whose pooled speech changed in its likeliest Voice, more speech
        first, telling `on_move` and `on_merge` of each move and merge; gives each Turn newly credited, with its voice."""
        heard_now: list[LocalSpeaker] = []
        for one in heard:
            phone = self._phones[one.phone]
            for part in one.turns:
                within = [t for t in phone.turns.get(part.speaker, []) if t.start <= part.start and part.end <= t.end]
                for turn in within[-1:]:
                    local = self._locals.setdefault(
                        (one.phone, part.speaker), LocalSpeaker(one.phone, part.speaker, watched=self._recorder.keeps)
                    )
                    local.hear(turn)
                    heard_now.append(local)
        pooled = {local: each for local in self._locals.values() if (each := local.pooled()) is not None}
        if self._recorder.keeps:
            self._recorder.asked(
                tuple(
                    LocalSpeakerAsked(
                        local.phone, local.speaker, *local.stretches[-1], tuple(each.summed.tolist()), each.seconds
                    )
                    for local, each in pooled.items()
                )
            )
        # Two Local speakers heard at once on one Phone are never one Voice: the one with less speech leaves it.
        apart = {
            min(local, other, key=lambda one: pooled[one].seconds)
            for local in heard_now
            if local.voice is not None
            for other in self._voices.heard_at_once_in_its_voice(local)
        }
        for local in sorted(apart, key=lambda local: -pooled[local].seconds):
            self._revisit(local, on_move, on_merge)
        for local in to_ask(pooled, self._asked):
            if local.voice is not None:
                self._revisit(local, on_move, on_merge)
                continue
            answer = self._voices.decide(local, self._decision)
            if self._recorder.keeps:
                self._said_asked(local, None, answer)
        if self._recorder.keeps:
            self._watch_drift()
        credited: list[tuple[Turn, int]] = []
        for local in self._locals.values():
            if local.voice is None:
                continue
            for turn in self._phones[local.phone].turns.get(local.speaker, []):
                if turn.voice is None:
                    turn.voice = local.voice
                    credited.append((turn, local.voice))
                    if self._recorder.keeps:
                        self._said_credited(local, turn)
        return credited

    def name(self, voice: int, name: str, on_merge: OnMerge) -> None:
        """Gives the Voice numbered `voice` the Voice name `name`, telling `on_merge` of each merge it makes. A
        number no voice has now, such as one just merged into another, names nobody."""
        named = [one for one, number in self._numbers.items() if number == voice and one in self._voices]
        if named:
            self._merge(self._voices.name(named[0], name), on_merge)

    def names(self) -> dict[int, str]:
        """Each numbered voice's Voice name, by its number."""
        return {self._numbers[voice]: name for voice, name in self._voices.named().items() if voice in self._numbers}

    def changed_elsewhere(self, voice_id: str, voice: EnrolledVoice | None) -> None:
        """Follows a change made elsewhere to the Enrolled voice whose id is `voice_id`: now `voice`, or forgotten."""
        self._voices.changed_elsewhere(voice_id, voice)

    def enrolled(self) -> tuple[EnrolledVoice, ...]:
        """The session's Group's Enrolled voices as they are to be kept now."""
        return self._voices.enrolled()

    def _revisit(self, local: LocalSpeaker, on_move: OnMove, on_merge: OnMerge) -> None:
        """Asks the Voice decision again of `local`, decided before, and moves it, its Turns and lines, to its likeliest
        answer if that is now another voice: a merge if its voice holds nothing more, else a move."""
        answer = self._voices.revisit(local, self._decision)
        if answer is None:
            return
        into = answer.voice
        was = local.voice
        assert was is not None
        kept = tuple(other for other in self._locals.values() if other.voice == was and other is not local)
        emptied = self._voices.move(local, into)
        for turn in self._phones[local.phone].turns.get(local.speaker, []):
            if turn.voice is not None:
                turn.voice = into
        if self._recorder.keeps:
            self._said_asked(local, was, answer)
        if emptied is not None:
            self._merged(emptied, into, on_merge, f"its last Local speaker, {local.speaker} on {local.phone}, moved")
        else:
            on_move(Moved(local, kept), was, into)
        if self._recorder.keeps:
            for turn in self._phones[local.phone].turns.get(local.speaker, []):
                if turn.voice is not None:
                    self._said_credited(local, turn)

    def _merge(self, merges: list[tuple[int, int]], on_merge: OnMerge) -> None:
        """Makes each of `merges`, the merged voice's turns and lines going on as the other's, telling `on_merge` of
        each."""
        for merged, into in merges:
            self._merged(merged, into, on_merge, "both were given one Voice name")

    def _merged(self, merged: int, into: int, on_merge: OnMerge, why: str) -> None:
        """Makes the merge of `merged` into `into`, already made among the voices, its turns and lines going on as the
        other's, telling `on_merge`; `why` says why it was made."""
        called = f"{self._called(merged)} was merged into {self._called(into)}"
        for local in self._locals.values():
            if local.voice == merged:
                local.voice = into
        for phone in self._phones.values():
            for turns in phone.turns.values():
                for turn in turns:
                    if turn.voice == merged:
                        turn.voice = into
        was = self._numbers.get(merged)
        now: int | None = None
        if was is not None:
            if into not in self._numbers:
                self._numbers[into] = was
            else:
                now = self._numbers[into]
        on_merge(merged, into, was, now)
        if self._recorder.keeps:
            self._recorder.said(Saying("Who said it", None, "voices merged", f"{called}: {why}."))

    def _called(self, voice: int) -> str:
        """What Phones call `voice`: its number, once a word is kept for it; until then, its Voice number, and
        its Voice name if it has one, as a Enrolled voice has from the start."""
        if voice in self._numbers:
            return f"Voice {self._numbers[voice]}"
        name = self._voices.named().get(voice)
        return f"voice #{voice}" + ("" if name is None else f' ("{name}")') + ", not shown yet"

    def _watch_drift(self) -> None:
        """Flags, by the Voice decision, each Local speaker whose last RECENT_SECONDS of ended Turns start to sound more
        like another Voice, or someone new, than its own speech before them; once, until it sounds like itself again."""
        for local in self._locals.values():
            asked = local.recent(RECENT_SECONDS)
            if asked is None or local.voice is None:
                continue
            if asked.before is None:
                continue
            others = [(voice, heard) for voice, heard in self._voices.heard() if voice != local.voice]
            heard = [asked.before] + [heard for _, heard in others]
            likeliest, chance = self._decision.likeliest(asked.speech, heard)
            drifting = likeliest != 0
            was, self._drifting[local] = self._drifting.get(local, False), drifting
            if not drifting or was:
                continue
            _, chances = self._decision.chances(asked.speech, heard)
            sounds_like = None if likeliest is None else self._called(others[likeliest - 1][0])
            like = "no known voice" if sounds_like is None else sounds_like
            start, end = asked.start, asked.end
            self._recorder.said(
                Saying(
                    "Who said it",
                    local.phone,
                    f"Local speaker {local.speaker} drifted",
                    f"Local speaker {local.speaker}'s speech from {start:.1f} s to {end:.1f} s sounds more like {like} "
                    f"than its own before it: the Voice decision found it {chance:.2f} likely {like}, against "
                    f"{chances[0]:.2f} its own. Only flagged: nothing was split or moved.",
                    drift=DriftFlag(start, end, sounds_like),
                )
            )

    def _said_asked(self, local: LocalSpeaker, was: int | None, answer: Answer) -> None:
        """Says `local` joined `answer`'s voice, the Voice decision's likeliest answer, or moved there from `was`."""
        seconds = sum(end - start for start, end in local.stretches)
        to = "a new voice" if answer.made else self._called(answer.voice)
        likely = "someone new" if answer.made else to
        if was is None:
            label, how, asked = f"joined {to}", f"joined {to}", ""
        else:
            label = how = f"moved from {self._called(was)} to {to}"
            how, asked = f"{how}, with its earlier lines", "asked again as its speech grew, "
        self._recorder.said(
            Saying(
                "Who said it",
                local.phone,
                f"Local speaker {local.speaker} {label}",
                f"Local speaker {local.speaker}, heard {seconds:.1f} s so far, {how}: {asked}the Voice decision found "
                f"it {answer.chance:.2f} likely {likely}, {'now ' if asked else ''}its likeliest answer.",
            )
        )

    def _said_credited(self, local: LocalSpeaker, turn: Turn) -> None:
        """Says `turn`, of `local`, was given to its voice."""
        assert local.voice is not None
        given = TurnGivenToVoice(turn.start, turn.end, self._called(local.voice))
        self._recorder.said(
            Saying(
                "Who said it",
                local.phone,
                f"given to {given.voice}",
                f"The turn from {turn.start:.1f} s to {turn.end:.1f} s was given to {given.voice}, as its Local speaker "
                f"{local.speaker} was.",
                given=given,
            )
        )


@dataclass(frozen=True)
class Moved:
    """What of its voice a Local speaker took as it moved: speech nearest its Turns rather than those of the Local
    speakers its voice kept."""

    _local: LocalSpeaker
    _kept: tuple[LocalSpeaker, ...]

    def said(self, phone: str, start: float, end: float) -> bool:
        """Whether speech heard on the Phone named `phone` from `start` to `end` went with it."""
        everyone = (self._local, *self._kept)
        return self._nearest([one for one in everyone if one.phone == phone] or everyone, start, end)

    def at(self, moment: float) -> bool:
        """Whether speech heard at `moment` on any Phone went with it."""
        return self._nearest((self._local, *self._kept), moment, moment)

    def _nearest(self, theirs: Sequence[LocalSpeaker], start: float, end: float) -> bool:
        return max(theirs, key=lambda one: _nearness(one, start, end)) is self._local


def _nearness(local: LocalSpeaker, start: float, end: float) -> tuple[float, float]:
    """How much of `start` to `end` `local`'s Turns cover, then how near the nearest lies, nearer being more."""
    covered = sum(max(0.0, min(end, to) - max(start, since)) for since, to in local.stretches)
    nearest = min((apart((start, end), stretch) for stretch in local.stretches), default=float("inf"))
    return covered, -nearest
