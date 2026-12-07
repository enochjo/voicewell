"""Playing here (spec #433): a Bench run on the Mac, never renting a GPU."""

from dataclasses import asdict, dataclass

from voicewell.bench.hearings import AS_HEARD, AsHeard, PlayedBack, QuickLookHearings
from voicewell.bench.mac import TurnToPlay
from voicewell.bench.clip_set import TestClip
from voicewell.bench.scoring.measures import ClipResult
from voicewell.bench.scoring.scoring import score, scored_for_the_reader
from voicewell.bench.scoring.translation_closeness import Translated, TranslationCloseness


@dataclass(frozen=True)
class Played:
    """`played_with` is everything besides the audio that changes what the models hear (ADR 141)."""

    played_with: dict[str, object]
    clips: dict[str, ClipResult]


def played_here(hearings: QuickLookHearings, *, turn: TurnToPlay, reading: AsHeard | TranslationCloseness) -> Played:
    """Never rents a GPU. Stops as `hearings` does when a Recorded hearing is missing."""
    read = reading if isinstance(reading, AsHeard) else reading.translating
    played = {clip.name: _scored(clip, played_back, reading) for clip, played_back in hearings.played_back(read, turn)}
    return Played(asdict(hearings.heard_with), played)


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
