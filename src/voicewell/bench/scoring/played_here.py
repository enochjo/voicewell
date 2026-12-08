"""Playing here (spec #433): a Bench run on the Mac, never renting a GPU."""

from collections.abc import Collection, Generator, Mapping
from contextlib import nullcontext
from dataclasses import asdict, dataclass

from voicewell.bench.checkout import Checkout
from voicewell.bench.hearings import AS_HEARD, AsHeard, PlayedBack, QuickLookHearings, check
from voicewell.bench.mac import Mac, TurnToPlay
from voicewell.bench.clip_set import QuickLook, TestClip
from voicewell.bench.scoring.measures import ClipResult
from voicewell.bench.scoring.scoring import score, scored_for_the_reader
from voicewell.bench.scoring.translation_closeness import (
    Translated,
    TranslatingWithReferences,
    TranslationCloseness,
    translation_closeness,
)
from voicewell.hearing.candidates import TODAY, Candidate
from voicewell.hearing.timeline import hearing_times
from voicewell.played_table import Moment, Received


@dataclass(frozen=True)
class ToPlay:
    """A Quick look, from `candidate`'s Recorded hearings (spec #531), keeping each Test clip's Intestines unless
    `intestines` is false, as `--no-intestines` asks."""

    quick_look: QuickLook
    reading: AsHeard | TranslatingWithReferences
    intestines: bool
    candidate: Candidate = TODAY


@dataclass(frozen=True)
class Played:
    """`played_with` is everything besides the audio that changes what the models hear (ADR 141)."""

    played_with: dict[str, object]
    clips: dict[str, ClipResult]
    # What each Phone received during each Test clip, by the clip's name, kept for Watching (ADR 159).
    received: dict[str, Mapping[str, tuple[Received, ...]]]
    # Each Test clip's Intestines, by its name, or None for a clip played without keeping them.
    intestines: dict[str, tuple[Moment, ...] | None]


@dataclass(frozen=True)
class PlayingHere:
    """A Quick look made ready to play here, on the Mac, as a Bench run plays it."""

    hearings: QuickLookHearings
    reading: AsHeard | TranslationCloseness
    intestines: bool

    def played_back(self, turn: TurnToPlay) -> Generator[tuple[TestClip, PlayedBack]]:
        """Each Test clip played back, in order, in `turn`, never renting a GPU; stops as the hearings do when a
        Recorded hearing is missing or refuses to replay."""
        read = self.reading if isinstance(self.reading, AsHeard) else self.reading.translating
        return self.hearings.played_back(read, turn, self.intestines)

    def scored(self, clip: TestClip, played_back: PlayedBack) -> ClipResult:
        """`clip` played back, scored as a Bench run scores it."""
        return _scored(clip, played_back, self.reading)


def playing_here(mac: Mac, to_play: ToPlay, checkout: Checkout, scored: Collection[str]) -> PlayingHere:
    """`to_play` made ready to play in `checkout`, with the Translation closeness of the Test clips named `scored` made
    ready when it is translated. Stops, playing nothing, when a translated reading's first, small translation fails."""
    check(to_play.reading if isinstance(to_play.reading, AsHeard) else to_play.reading.translating)
    candidate = to_play.candidate
    reading: AsHeard | TranslationCloseness = AS_HEARD
    if isinstance(to_play.reading, TranslatingWithReferences):
        answer_keys = {
            clip.name: clip.answer_key
            for clips in to_play.quick_look.test_clips.values()
            for clip in clips
            if clip.name in scored
        }
        # The true words are translated live at the candidate's Beat, as its system plays (#554).
        with hearing_times(candidate.times_heard):
            reading = translation_closeness(to_play.reading, answer_keys, to_play.quick_look.test_clip_set)
    hearings = QuickLookHearings(to_play.quick_look, candidate, checkout.builds(candidate), mac.shelf)
    return PlayingHere(hearings, reading, to_play.intestines)


def played_here(playing: PlayingHere, turn: TurnToPlay) -> Played:
    """Every Test clip played back in `turn` and scored."""
    played, received, intestines = {}, {}, {}
    with nullcontext() if isinstance(playing.reading, AsHeard) else playing.reading.made_while_playing():
        for clip, played_back in playing.played_back(turn):
            played[clip.name] = playing.scored(clip, played_back)
            received[clip.name] = played_back.played.received
            intestines[clip.name] = played_back.played.intestines
    return Played(asdict(playing.hearings.heard_with), played, received, intestines)


def _scored(clip: TestClip, played_back: PlayedBack, reading: AsHeard | TranslationCloseness) -> ClipResult:
    scored = score(played_back.played, clip)
    translation = AS_HEARD if isinstance(reading, AsHeard) else reading.of(clip.name, played_back)
    # Only a clip whose every live translation answered is scored for its reader (spec #470).
    reader = scored_for_the_reader(played_back.played) if isinstance(translation, Translated) else None
    replayed = played_back.replayed
    return ClipResult(
        clip.name,
        scored,
        reader,
        replayed.largest_place_gap,
        replayed.near_the_limit,
        played_back.card,
        translation,
    )
