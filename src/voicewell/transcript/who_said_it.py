"""Who said it: every rule about which Voice each Turn is, and so each word and Saved line, in one
place, so the rest of the Transcript asks only it about voices."""

import bisect
from collections.abc import Callable, Mapping, Sequence

import numpy as np

from voicewell.hearing import Heard
from voicewell.trace import TurnGivenToVoice, Recorder, Saying
from voicewell.transcript.learned_numbers import CLUSTERING_THRESHOLD, SPEAKER_SCORER, VOICE_VS_VOICE
from voicewell.transcript.speaker_scorer import (
    RECENT_SECONDS,
    WHOLE_VOICE_SECONDS,
    SpeakerScorerNumbers,
    TurnHeard,
    VoiceVsVoiceNumbers,
)
from voicewell.transcript.turns import REMEMBERED_SECONDS, Phone, Turn
from voicewell.transcript.voices import EnrolledVoice, Voices

__all__ = ["WhoSaidIt"]

# Told of each merge, in the order merged: the voice merged, the one it was merged into, the merged voice's number or
# None, and the number its Saved lines take from now on, or None if they keep theirs.
OnMerge = Callable[[int, int, int | None, int | None], None]


class WhoSaidIt:
    """Who said each turn and line of a session: groups the Diarizer's turns into Voices by sound, the Group's
    Enrolled voices among them from the start, merges voices that turn out to be one person, and gives each voice a
    number once a word is kept for it, so a cough, or a Enrolled voice never heard, is never shown. A Voice name given
    to two voices makes them one."""

    def __init__(
        self,
        enrolled: tuple[EnrolledVoice, ...],
        recorder: Recorder,
        phones: Mapping[str, Phone],
        numbers: SpeakerScorerNumbers = SPEAKER_SCORER,
        threshold: float = CLUSTERING_THRESHOLD,
        whole_voices: VoiceVsVoiceNumbers = VOICE_VS_VOICE,
    ) -> None:
        self._recorder = recorder
        self._phones = phones
        self._numbers_learned = numbers
        self._threshold = threshold
        self._whole_voices = whole_voices
        # Every Voice a turn is credited to, and each voice's number once a word is kept for it.
        self._voices = Voices(enrolled)
        self._numbers: dict[int, int] = {}
        # Each turn still going, with its Phone's name: heard at its Phone's last beat.
        self._going: dict[Turn, str] = {}
        # Each Phone's Diarizer frames, by its name, in order: when each was, and the second-likeliest speaker's chance.
        self._frames: dict[str, tuple[list[float], list[float]]] = {}

    def number(self, voice: int) -> int:
        """`voice`'s number, numbering it next if it has none: a word is kept for it."""
        return self._numbers.setdefault(voice, max(self._numbers.values(), default=0) + 1)

    def number_of(self, voice: int) -> int | None:
        """`voice`'s number, or None while no word is kept for it."""
        return self._numbers.get(voice)

    def credit_beat(self, heard: Sequence[Heard]) -> list[tuple[Turn, int]]:
        """Credits each turn going at a beat, once `heard` is added to its Phones' turns, and gives each turn whose
        voice is new or changed, with its voice, in the order credited."""
        for one in heard:
            self._hear_frames(one)
        going: dict[Turn, str] = {}
        for one in heard:
            phone = self._phones[one.phone]
            for part in one.turns:
                within = [t for t in phone.turns.get(part.speaker, []) if t.start <= part.start and part.end <= t.end]
                for turn in within[-1:]:
                    going[turn] = one.phone
        heard_here = {one.phone for one in heard}
        self._going |= going
        # A turn whose speaker started another after it on its Phone has ended, and is finished as soon as it has a
        # voice, so the next turn is asked against it; so is one its Phone was heard without.
        ended = {turn for turn, name in self._going.items() if self._ended(turn, name)}
        for turn, name in list(self._going.items()):
            if turn.voice is not None and (turn in ended or (name in heard_here and turn not in going)):
                self._finish(turn, name)
        # Every turn going is asked, those of Phones not heard here too, so two Phones' turns at the same moment are
        # asked against each other however their Phones' beats arrive.
        turns = list(self._going)
        asked = [
            TurnHeard(name, turn.start, turn.end, _scaled(turn), self._someone_else(name, turn.start, turn.end))
            for turn, name in self._going.items()
        ]
        grouped, made = self._voices.group(
            asked, [turn.voice for turn in turns], self._numbers_learned, self._threshold
        )
        credited: list[tuple[Turn, int]] = []
        for turn, (now, *chances), as_asked in zip(turns, grouped, asked, strict=True):
            if now == turn.voice:
                continue
            if self._recorder.keeps:
                # A voice made here is said as new for the first turn credited to it.
                self._said_credited(as_asked, now, chances, new=now in made)
                made.discard(now)
            turn.voice = now
            credited.append((turn, now))
        for turn in ended & set(self._going):
            self._finish(turn, self._going[turn])
        return credited

    def heard_to_the_end(self, phone: str) -> None:
        """The Phone named `phone` was heard to the end: each of its turns going is finished, pooled into its voice."""
        for turn, name in list(self._going.items()):
            if name == phone:
                self._finish(turn, name)

    def settle(self, now: float, on_merge: OnMerge) -> None:
        """After a beat is taken and its lines saved, `now` on the session's clock: merges every two whole voices that
        sound like one person, telling `on_merge` of each."""
        self._merge(self._voices.merge(now, self._whole_voices, self._threshold), on_merge)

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

    def _merge(self, merges: list[tuple[int, int, float | None]], on_merge: OnMerge) -> None:
        """Makes each of `merges`, the merged voice's turns and lines going on as the other's, telling `on_merge` of
        each."""
        for merged, into, likeness in merges:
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
            if now is None or not self._recorder.keeps:
                continue
            why = (
                "both were given one Voice name"
                if likeness is None
                else f"{likeness:.2f} likely one person as whole voices, each holding at least {WHOLE_VOICE_SECONDS:g} s of "
                f"speech and one spoken in the last {RECENT_SECONDS:g} s, at least the Clustering threshold "
                f"{self._threshold}"
            )
            self._recorder.said(
                Saying("Who said it", None, "voices merged", f"Voice {was} was merged into Voice {now}: {why}.")
            )

    def _ended(self, turn: Turn, phone: str) -> bool:
        """Whether `turn`, on the Phone named `phone`, has ended: its speaker started another turn after it there."""
        return not any(turns and turns[-1] is turn for turns in self._phones[phone].turns.values())

    def _finish(self, turn: Turn, phone: str) -> None:
        """`turn`, going on the Phone named `phone`, is finished: its voice is fixed, and its voiceprint pooled there."""
        del self._going[turn]
        if turn.voice is not None and turn.voice in self._voices:
            self._voices.pool(turn.voice, phone, _scaled(turn), turn.start, turn.end)

    def _hear_frames(self, heard: Heard) -> None:
        """Keeps the Diarizer's frames `heard` holds, each as when it was and the second-likeliest speaker's chance
        then, forgetting those older than turns are remembered."""
        times, chances = self._frames.get(heard.phone, ([], []))
        kept = list(zip(times, chances, strict=True))
        for step in heard.chances:
            seconds = (step.end - step.start) / max(len(step.frames), 1)
            for at, frame in enumerate(step.frames):
                kept.append((step.start + (at + 0.5) * seconds, sorted([*frame, 0.0, 0.0], reverse=True)[1]))
        kept.sort()
        latest = kept[-1][0] if kept else 0.0
        kept = [(at, chance) for at, chance in kept if at > latest - REMEMBERED_SECONDS]
        self._frames[heard.phone] = ([at for at, _ in kept], [chance for _, chance in kept])

    def _someone_else(self, phone: str, start: float, end: float) -> float:
        """The Diarizer's chance someone else talks too on the Phone named `phone` from `start` to `end`: the mean of
        the second-likeliest speaker's chance over its frames then, 0 with none."""
        times, chances = self._frames.get(phone, ([], []))
        within = chances[bisect.bisect_left(times, start) : bisect.bisect_left(times, end)]
        return sum(within) / len(within) if within else 0.0

    def _called(self, voice: int) -> str:
        """What Phones call `voice`: its number, once a word is kept for it; until then, its Voice number, and
        its Voice name if it has one, as a Enrolled voice has from the start."""
        if voice in self._numbers:
            return f"Voice {self._numbers[voice]}"
        name = self._voices.named().get(voice)
        return f"voice #{voice}" + ("" if name is None else f' ("{name}")') + ", not shown yet"

    def _said_credited(self, turn: TurnHeard, voice: int, chances: list[float | None], *, new: bool) -> None:
        given = TurnGivenToVoice(turn.start, turn.end, None if new else self._called(voice))
        to = given.voice or "a new voice"
        not_shown = ", a voice no Phone shows yet," if not new and voice not in self._numbers else ""
        likeliest = [
            f"{chance:.2f} likely the same person as {against}"
            for chance, against in zip(
                chances, ("the likeliest voice", "another Phone's turn at that moment"), strict=True
            )
            if chance is not None
        ]
        why = (
            f"{' and '.join(likeliest)}, against the Clustering threshold {self._threshold}"
            if likeliest
            else "there was no voice or other Phone's turn to ask about"
        )
        self._recorder.said(
            Saying(
                "Who said it",
                turn.phone,
                f"given to {to}",
                f"The turn from {turn.start:.1f} s to {turn.end:.1f} s was given to {to}{not_shown}: {why}.",
                given=given,
            )
        )


def _scaled(turn: Turn) -> np.ndarray:
    """`turn`'s voiceprint, scaled to a length of 1."""
    values = np.array(turn.voiceprint.values)
    length = float(np.linalg.norm(values))
    return values / length if length else values
