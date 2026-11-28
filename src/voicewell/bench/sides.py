"""The two sides a Bench run on a branch plays (spec #58, story 80): main's code and the branch's, each playing the
same Test clips from its own Recorded hearings and scoring them by its own code."""

import json
import traceback
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.recorded_hearings import Replaying, Unheard, replay
from voicewell.bench.scoring import ClipScore, score
from voicewell.bench.test_clip_set import Recipe, Stopped, open_test_clip_set
from voicewell.hearing import Replayed, heard_with


# Every measure a Test clip is scored by, each a field of its ClipResult that a Scenario's mean is taken of and a
# comparison moves on (ADRs 66, 71): the headline, greedy tcORC-WER, what makes up the headline, then speed.
MEASURES = (
    "tcpwer",
    "greedy_tcorc_wer",
    "wrong_person",
    "missed",
    "extra",
    "misheard",
    "overheard",
    "speed_median_s",
    "speed_90th_percentile_s",
)


@dataclass(frozen=True)
class Unscored:
    """A Test clip whose Recorded hearing replayed but whose Transcript couldn't be scored, and why (ADR 71)."""

    why: str


@dataclass(frozen=True)
class ClipResult:
    """One Test clip's measures, as the results file holds them (ADR 66): tcpWER, greedy tcORC-WER (ADR 71) and the wrong
    share, and the words missed, extra, Overheard within extra, and misheard by tcpWER, each as a share of the words
    said; speed, the median and 90th percentile delay in seconds from a word being said to it becoming final, of the
    words tcpWER counts as right, or None when none was; and the counts behind the shares."""

    name: str
    tcpwer: float
    greedy_tcorc_wer: float
    wrong_person: float
    missed: float
    extra: float
    misheard: float
    overheard: float
    speed_median_s: float | None
    speed_90th_percentile_s: float | None
    words_said: int
    wrong_words: int
    missed_words: int
    extra_words: int
    misheard_words: int
    overheard_words: int
    # The largest gap, in samples, between where a beat fell and where the clip's Recorded hearing kept it, whether
    # it passed half the limit (ADR 68), and the kind of Card that heard the clip.
    largest_place_gap_samples: int
    place_gap_warning: bool
    card: str

    @classmethod
    def of(cls, name: str, scored: ClipScore, replayed: Replayed, card: str) -> "ClipResult":
        """Test clip `name`'s measures from its score, how its Recorded hearing `replayed`, and its `card`."""
        return cls(
            name=name,
            **{measure: getattr(scored, measure) for measure in MEASURES},
            words_said=scored.words_said,
            wrong_words=scored.wrong_words,
            missed_words=scored.missed_words,
            extra_words=scored.extra_words,
            misheard_words=scored.misheard_words,
            overheard_words=scored.overheard_words,
            largest_place_gap_samples=replayed.largest_place_gap,
            place_gap_warning=replayed.near_the_limit,
            card=card,
        )


@dataclass(frozen=True)
class Played:
    """How one side played its Test clips: what it `played_with`, as the results file holds it, its `commit` and
    everything besides the audio that changes what the models hear (ADRs 46, 68); and each clip's outcome, by its
    name."""

    played_with: dict[str, object]
    clips: dict[str, ClipResult | Unheard | Unscored]


def written(played: Played) -> str:
    """How a side `played`, as one side hands it to the Bench run that asked; `read` reads it back."""
    return json.dumps(
        {
            "played_with": played.played_with,
            "clips": {
                name: {"scored": asdict(outcome)}
                if isinstance(outcome, ClipResult)
                else {"unheard" if isinstance(outcome, Unheard) else "unscored": outcome.why}
                for name, outcome in played.clips.items()
            },
        }
    )


def read(text: str) -> Played:
    """How a side played, from what `written` wrote."""
    kept = json.loads(text)
    played: dict[str, ClipResult | Unheard | Unscored] = {}
    for name, outcome in kept["clips"].items():
        match outcome:
            case {"scored": measures}:
                played[name] = ClipResult(**measures)
            case {"unheard": why}:
                played[name] = Unheard(why)
            case {"unscored": why}:
                played[name] = Unscored(why)
            case _:
                raise AssertionError(f"{name} was written as no side writes: {outcome}")
    return Played(kept["played_with"], played)


class Side(Protocol):
    """The code one side of a Bench run plays, main's or the branch's, as its `name` says, such as "main"."""

    name: str

    def code(self) -> Mapping[str, bytes]:
        """The code a GPU remaking this side's Recorded hearings is sent, each file at its path in the checkout."""
        ...

    def play(self, fingerprint: str, test_clips: Mapping[str, str | None], card_kind: str | None) -> Played | Stopped:
        """What this side played with, and each Test clip named in `test_clips`, of the set kept under `fingerprint`, played on this machine from
        this side's Recorded hearing, made on the kind of Card named `card_kind` when it names one, as `replay` picks
        it, trying first those made on the kind `test_clips` gives the clip, when it gives one; and scored by tcpWER against its Answer key (ADR 66), by its name; Unheard, saying
        why, when it has no Recorded hearing that replays; Unscored, saying why, when its Transcript can't be scored,
        its traceback printed. Stopped when the set can't be opened."""
        ...


class PlayedHere:
    """A side named `name` played by the code of this process, of the commit named `commit`, on `scenarios`, from the
    Recorded hearings on `shelf` made by a Listener whose models are at `builds`, keeping its copies of Test clip sets
    in `local_copies`; a GPU remaking its hearings is sent `code`."""

    def __init__(
        self,
        name: str,
        commit: str,
        scenarios: Sequence[Recipe],
        shelf: HomeShelf,
        local_copies: Path,
        builds: tuple[str, ...],
        code: Mapping[str, bytes],
    ) -> None:
        self.name = name
        self.builds = builds
        self._commit = commit
        self._scenarios = scenarios
        self._shelf = shelf
        self._local_copies = local_copies
        self._code = code

    def code(self) -> Mapping[str, bytes]:
        return self._code

    def play(self, fingerprint: str, test_clips: Mapping[str, str | None], card_kind: str | None) -> Played | Stopped:
        opened = open_test_clip_set(self._scenarios, fingerprint, self._shelf, self._local_copies)
        if isinstance(opened, Stopped):
            return opened
        round_trips = {recipe.scenario: recipe.timing_check_round_trip_seconds for recipe in self._scenarios}
        played: dict[str, ClipResult | Unheard | Unscored] = {}
        for clip in opened.test_clips:
            if clip.name not in test_clips:
                continue
            match replay(clip, self.builds, round_trips[clip.scenario], self._shelf, card_kind, test_clips[clip.name]):
                case Unheard() as unheard:
                    played[clip.name] = unheard
                case Replaying(transcript, replayed, card):
                    try:
                        scored = score(transcript, clip.answer_key)
                    # Rather than lose the run's other scores and what its remake cost (ADR 71).
                    except Exception as failure:  # noqa: BLE001 - a clip that can't be scored, for whatever reason.
                        traceback.print_exc()
                        played[clip.name] = Unscored(f"{clip.name}'s Transcript couldn't be scored ({failure})")
                        continue
                    played[clip.name] = ClipResult.of(clip.name, scored, replayed, card)
        return Played({"commit": self._commit, **asdict(heard_with(self.builds))}, played)
