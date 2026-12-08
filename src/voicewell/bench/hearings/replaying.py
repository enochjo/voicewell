"""The Recorded hearings a Quick look needs (spec #58, #605): which of its Test clips have none usable, and why, and
playing back the rest, on the Mac, free. `scripts/bench` and `scripts/bench remake-hearings` both ask here, so they
always agree."""

import asyncio
from collections.abc import Generator
from dataclasses import dataclass

from voicewell.bench.clip_set import QuickLook, TestClip
from voicewell.bench.hearings.hearings_shelf import HearingsShelf, WayOfHearing
from voicewell.bench.hearings.translating import AS_HEARD, AsHeard, ClipReading, Translating
from voicewell.bench.mac import TurnToPlay, taking
from voicewell.bench.stopped import Stopped
from voicewell.group_voices import GroupVoices
from voicewell.hearing import HeardWith, Refused, Replay, Replayed, heard_with
from voicewell.hearing.candidates import TODAY, Candidate
from voicewell.hearing.timeline import hearing_times
from voicewell.home_shelf import HomeShelf
from voicewell.played_table import PlayedTable

# The command that plays the Bench, as remaking's and scoring's messages name it.
BENCH = "scripts/bench"
_NONE_KEPT = "none is kept of its audio heard with these builds, window seconds, times heard, converter and listening"


@dataclass(frozen=True)
class PlayedBack:
    played: PlayedTable
    replayed: Replayed
    card: str
    # Every live translation gave a whole answer; always, read as heard.
    answered: bool


@dataclass(frozen=True)
class Unheard:
    """`why` is plain English naming any Phone."""

    why: str


@dataclass(frozen=True)
class Missing:
    """`whys` holds, by Test clip name, why it has no usable Recorded hearing, in plain English."""

    whys: dict[str, str]
    candidate: Candidate

    @property
    def said(self) -> str:
        """What both commands say: the Test clips, why, and the remake command."""
        many = len(self.whys) != 1
        listed = "".join(f"- {name}: {why}\n" for name, why in self.whys.items())
        named = "" if self.candidate == TODAY else f" --candidate {self.candidate.name}"
        return (
            f"{len(self.whys)} of the Test clips a Quick look plays {'have' if many else 'has'} no usable Recorded "
            f"hearing heard as this code hears:\n{listed}"
            f"Run {BENCH} remake-hearings{named} to remake them on a rented GPU, then run the Bench again."
        )


class QuickLookHearings:
    """The Recorded hearings `quick_look`'s Test clips need, heard as `candidate` hears with models at `builds`."""

    def __init__(self, quick_look: QuickLook, candidate: Candidate, builds: tuple[str, ...], shelf: HomeShelf) -> None:
        self._clips = [clip for clips in quick_look.test_clips.values() for clip in clips]
        self._candidate = candidate
        self._builds = builds
        self._hearings = HearingsShelf(shelf)
        # Everything besides the audio that changes what the models hear (ADR 141).
        self.heard_with: HeardWith = heard_with(builds, candidate.times_heard)

    def missing(self, turn: TurnToPlay) -> Missing | None:
        """Plays back every Test clip, as heard, in `turn`: only replaying shows a stale hearing (ADR 141)."""
        voices = _the_runs_group()
        with taking(turn):
            played = {clip.name: self._replay(clip, AS_HEARD, voices, intestines=False) for clip in self._clips}
        whys = {name: unheard.why for name, unheard in played.items() if isinstance(unheard, Unheard)}
        return Missing(whys, self._candidate) if whys else None

    def played_back(
        self, reading: AsHeard | Translating, turn: TurnToPlay, intestines: bool
    ) -> Generator[tuple[TestClip, PlayedBack]]:
        """Each Test clip played back, in `turn`, keeping its Intestines when `intestines` asks. Raises Stopped, saying what `missing` would, before anything plays or
        a turn is taken when a Test clip has no hearing kept, and at the first whose every kept hearing refuses."""
        if none_kept := {
            clip.name: _NONE_KEPT for clip in self._clips if not self._hearings.kept_of(self._way_needed(clip))
        }:
            raise Stopped(Missing(none_kept, self._candidate).said)
        voices = _the_runs_group()
        with taking(turn):
            for clip in self._clips:
                match self._replay(clip, reading, voices, intestines):
                    case Unheard(why):
                        raise Stopped(Missing({clip.name: why}, self._candidate).said)
                    case PlayedBack() as played_back:
                        yield clip, played_back

    def _way_needed(self, clip: TestClip) -> WayOfHearing:
        return self._hearings.way_needed(clip, self._builds, self._candidate)

    def _replay(
        self, clip: TestClip, reading: AsHeard | Translating, voices: GroupVoices, intestines: bool
    ) -> PlayedBack | Unheard:
        """Plays the first kept hearing that replays, in the order they were kept, so a run plays the same Card's
        hearing as the runs before it (spec #58); a hearing is fetched only once every one before it has refused
        (#105). Else why none replays."""
        refusals = []
        remembered = voices.remembered()
        for kept in self._hearings.kept_of(self._way_needed(clip)):
            replaying = Replay(kept.read())
            clip_reading = ClipReading(reading)
            with hearing_times(self._candidate.times_heard):
                played = asyncio.run(clip.play(replaying, clip_reading, voices, intestines))
            match replaying.outcome():
                case Replayed() as replayed:
                    return PlayedBack(played, replayed, kept.heard_on().name, clip_reading.answered)
                case Refused(phone, why):
                    # A play that refused to replay names nobody for the Group's later sessions.
                    voices.keep(remembered)
                    refusals.append(f"{phone} {why}")
        return Unheard("; ".join(refusals) or _NONE_KEPT)


def _the_runs_group() -> GroupVoices:
    """A fresh Group voices for one run, kept in memory, so no other run reads it and runs repeat exactly (spec #470)."""
    return GroupVoices.kept_in_memory()
