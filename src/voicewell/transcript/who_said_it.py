"""Who said it, a part of the Transcript with an interface of its own: every rule about which Temporary voice each
Diarizer turn is, and so each word and Saved line, in one place, so the rest of the Transcript, its words and lines,
asks only it about voices (#710). The speaker scorer groups each beat's turns into voices and joins whole voices (spec
#709); then Voice names and the Recognising and Updating lines (ADR 167, spec #470)."""

import bisect
from collections.abc import Callable, Mapping, Sequence

import numpy as np

from voicewell.hearing import Heard
from voicewell.intestines import Recorder, Saying
from voicewell.transcript.learned_numbers import JOIN_DIAL, SPEAKER_SCORER, VOICE_VS_VOICE
from voicewell.transcript.speaker_scorer import (
    RECENT_SECONDS,
    WHOLE_VOICE_SECONDS,
    SpeakerScorerNumbers,
    TurnHeard,
    VoiceVsVoiceNumbers,
)
from voicewell.transcript.turns import REMEMBERED_SECONDS, Phone, Turn
from voicewell.transcript.voices import RECOGNISING_LINE, RememberedVoice, TemporaryVoices

__all__ = ["RememberedVoice", "WhoSaidIt"]

# Told of each join, in the order joined, by the Transcript, to carry it to its lines: the voice joined, the voice it
# was joined into, the joined voice's number, None if it had none, and the number its Saved lines are credited to from
# now on, None if they keep theirs, as the voice it was joined into had none and takes the joined voice's.
OnJoin = Callable[[int, int, int | None, int | None], None]


class WhoSaidIt:
    """Who said each turn and line of a session, as Temporary voices tell, from `phones`, the Transcript's Phones and
    their turns, which it credits; each voice numbered from 1 for the Phones once a word is kept for it, so a voice
    with no word, such as a cough's or a door's, is never shown.

    Who is talking is decided by sound, whichever Phone hears them (ADR 167), by the speaker scorer and its learned
    `numbers` (spec #709). At each beat, as `credit_beat` says, every turn the Diarizer heard there, one still going, is
    asked against every voice so far and every other Phone's turn at the same moment, "same person?", and joins the
    likeliest if that chance is at least the join dial, `dial`, else starts a voice of its own; two turns one Phone
    heard at the same moment are never one voice. A turn is re-asked at every beat it goes on, and once a beat of its
    Phone passes without it, it is finished: its voice is fixed, and its voiceprint is pooled into the voice's.

    After each beat, as `settle` says, two whole voices the voice-vs-voice question, with its learned `whole_voices`
    numbers, finds at least the join dial likely one person are joined into one, as Temporary voices join them: each
    holding WHOLE_VOICE_SECONDS of speech across Phones, the smaller having spoken within RECENT_SECONDS, the smaller
    joined into the other, its lines renamed, never their words (spec #709); and a voice with no name whose pooled
    speech sounds like one of the Group's Remembered voices takes its name.

    A voice may be given a Voice name by its number, as Temporary voices name it: one name is one person, so the same
    name given to two voices joins them as joining by sound does, and two voices with names of their own are never
    joined by sound (spec #470)."""

    def __init__(
        self,
        remembered: tuple[RememberedVoice, ...],
        recorder: Recorder,
        phones: Mapping[str, Phone],
        numbers: SpeakerScorerNumbers = SPEAKER_SCORER,
        dial: float = JOIN_DIAL,
        whole_voices: VoiceVsVoiceNumbers = VOICE_VS_VOICE,
    ) -> None:
        self._recorder = recorder
        self._phones = phones
        self._numbers_learned = numbers
        self._dial = dial
        self._whole_voices = whole_voices
        # Every Temporary voice a turn is credited to, and each voice's number once a word is kept for it.
        self._voices = TemporaryVoices(remembered)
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
        """The step at each beat, once `heard`, what each Phone heard there, is added to its Phone's turns: finishes
        each turn going that has ended or that its Phone, heard here, no longer hears, pooling it into its voice; then
        credits every turn still going, on any Phone, as the speaker scorer groups it, and finishes those that have
        ended. Gives each turn whose voice is new or changed, with its voice, in the order credited."""
        for one in heard:
            self._hear_frames(one)
        going: dict[Turn, str] = {}
        for one in heard:
            phone = self._phones[one.phone]
            for piece in one.turns:
                within = [
                    t for t in phone.turns.get(piece.speaker, []) if t.start <= piece.start and piece.end <= t.end
                ]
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
        grouped, made = self._voices.group(asked, [turn.voice for turn in turns], self._numbers_learned, self._dial)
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

    def settle(self, now: float, on_join: OnJoin) -> None:
        """After a beat is taken and its lines saved, `now` on the session's clock: joins every two whole voices that
        sound like one person, telling `on_join` of each, and recognises Remembered voices."""
        joins = self._voices.join(now, self._whole_voices, self._dial)
        recognised = self._voices.recognise()
        if self._recorder.keeps:
            for voice, name, likeness in recognised:
                self._recorder.said(
                    Saying(
                        "Who said it",
                        None,
                        f'recognised as "{name}"',
                        f'{self._called(voice)} was recognised as the Remembered voice "{name}": '
                        f"{likeness:.2f} alike, at or above the Recognising line {RECOGNISING_LINE}.",
                    )
                )
        self._join(joins, on_join)

    def name(self, voice: int, name: str, on_join: OnJoin) -> None:
        """Gives the Temporary voice numbered `voice` the Voice name `name`, as Temporary voices name a voice, telling
        `on_join` of each join it makes. A number no voice has now, such as one just joined into another, names
        nobody."""
        named = [one for one, number in self._numbers.items() if number == voice and one in self._voices]
        if named:
            self._join(self._voices.name(named[0], name), on_join)

    def names(self) -> dict[int, str]:
        """Each numbered voice's Voice name, by its number."""
        return {self._numbers[voice]: name for voice, name in self._voices.named().items() if voice in self._numbers}

    def remembered(self) -> tuple[RememberedVoice, ...]:
        """The session's Group's Remembered voices as they are to be kept now, as Temporary voices keep them."""
        return self._voices.remembered()

    def _join(self, joins: list[tuple[int, int, float | None]], on_join: OnJoin) -> None:
        """Makes each of `joins`, Temporary voices' joins, the joined voice's turns and lines going on as the other's,
        telling `on_join` of each. Each join that changes a voice shown is said to the Recorder, with how likely the two
        were one person, or that they were joined by their Voice name."""
        for joined, into, likeness in joins:
            for phone in self._phones.values():
                for turns in phone.turns.values():
                    for turn in turns:
                        if turn.voice == joined:
                            turn.voice = into
            was = self._numbers.get(joined)
            now: int | None = None
            if was is not None:
                if into not in self._numbers:
                    self._numbers[into] = was
                else:
                    now = self._numbers[into]
            on_join(joined, into, was, now)
            if now is None or not self._recorder.keeps:
                continue
            why = (
                "both were given one Voice name"
                if likeness is None
                else f"{likeness:.2f} likely one person as whole voices, each holding at least {WHOLE_VOICE_SECONDS:g} s of "
                f"speech and one spoken in the last {RECENT_SECONDS:g} s, at least the join dial {self._dial}"
            )
            self._recorder.said(
                Saying("Cleanup", None, "voices joined", f"Voice {was} was joined into Voice {now}: {why}.")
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
        then, forgetting those past REMEMBERED_SECONDS before the latest."""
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
        """What Phones call `voice`: its number, once a word is kept for it; until then, its Temporary voice number."""
        return f"Voice {self._numbers[voice]}" if voice in self._numbers else f"Temporary voice {voice}"

    def _said_credited(self, turn: TurnHeard, voice: int, chances: list[float | None], *, new: bool) -> None:
        to = "a new voice" if new else self._called(voice)
        unshown = ", a voice no Phone shows yet," if not new and voice not in self._numbers else ""
        likeliest = [
            f"{chance:.2f} likely the same person as {against}"
            for chance, against in zip(
                chances, ("the likeliest voice", "another Phone's turn at that moment"), strict=True
            )
            if chance is not None
        ]
        why = (
            f"{' and '.join(likeliest)}, against the join dial {self._dial}"
            if likeliest
            else "there was no voice or other Phone's turn to ask about"
        )
        self._recorder.said(
            Saying(
                "Who said it",
                turn.phone,
                f"credited to {to}",
                f"The turn from {turn.start:.1f} s to {turn.end:.1f} s was credited to {to}{unshown}: {why}.",
            )
        )


def _scaled(turn: Turn) -> np.ndarray:
    """`turn`'s voiceprint, scaled to a length of 1."""
    values = np.array(turn.voiceprint.values)
    length = float(np.linalg.norm(values))
    return values / length if length else values
