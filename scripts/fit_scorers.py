"""Makes the scorers' learned numbers (spec #709) from the training examples on the Fitting clip set, labelled from the
Answer key alone, and writes them into src/voicewell/transcript/learned_numbers.py. Run by scripts/fit-scorers.

The speaker scorer (#714): every turn as the Diarizer heard it at each beat, asked against each person's whole speech
heard before it, pooled as a voice is (the Answer key's ideal voices), and against every other Phone's turn at the same
moment, its inputs built by the app's own code and taught by logistic regression on the teaching meetings only,
without down-weighting different-person pairs (#701). It prints its honesty on the settings meetings: NCE, the chance
it gives against how often it is right, by tenths, and how well it ranks same-person pairs above others (AUC) in each
job.

The word scorer (#711, #717): each voice's row is built as the app builds it, the speaker scorer just fitted grouping
each clip's turns beat by beat as Who said it does, each row taught as whoever said most of it, from the Answer key;
lined up into spots and candidates by the app's own code, and taught by logistic regression on the teaching meetings
only. It prints its honesty on the settings meetings: NCE, and
the chance it gives against how often it is right, by tenths.

Reads, in the Mac's Bench folder: `training-examples/v1/` (the Home shelf's `training-examples/e04b98db/v1/`), for the
turns and the Answer key's words; and `training-examples-cache/`, every Grid run's words with the decoder's
runner-ups, as research/training_examples/make.py decoded them from the Fitting clip set's Recorded hearings.
"""

import bisect
import collections
import csv
import gzip
import math
import pickle
import re
import sys
import zlib
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import numpy.typing as npt
from chime_utils.text_norm.whisper_like import EnglishTextNormalizer

from voicewell.transcript.learned_numbers import JOIN_DIAL, WORD_SCORER
from voicewell.transcript.speaker_scorer import (
    WHOLE_VOICE_SECONDS,
    SpeakerScorerNumbers,
    TurnHeard,
    VoiceHeard,
    VoiceVsVoiceNumbers,
    rooms_of,
    turn_vs_turn,
    turn_vs_voice,
    voice_vs_voice,
)
from voicewell.transcript.voices import TemporaryVoices
from voicewell.transcript.word_scorer import (
    INPUTS,
    HeardWord,
    Kind,
    RowTurn,
    Spot,
    WordScorerNumbers,
    rows_of,
    spots_of,
)

LEARNED_NUMBERS = Path(__file__).resolve().parent.parent / "src" / "voicewell" / "transcript" / "learned_numbers.py"
# A candidate is right only if its middle lies within the Answer-key word's span widened by this many seconds (#699).
LIMIT_SECONDS = 0.15
# Ridge on each input's weight per spread of the input; none on the starting points (prototype #702).
RIDGE = 1.0
KINDS = (Kind.WORD, Kind.NOTHING, Kind.DROWNED)
# The Bench's spelling cleaner, CHiME-8's, as the Bench scores words with (bench/scoring/scoring.py).
_clean_up = EnglishTextNormalizer()


@dataclass(frozen=True)
class _Said:
    """One Answer-key word, its spelling already cleaned (spaces dropped), as the training examples hold it."""

    key: str
    start: float
    end: float

    def off_span(self, middle: float) -> float:
        return max(0.0, self.start - middle, middle - self.end)


@dataclass(frozen=True)
class _Example:
    """One spot of a person's row, whether each of its candidates is right, and whether the person is a teaching
    meeting's."""

    spot: Spot
    right: tuple[bool, ...]
    teaching: bool


def _key(spelling: str) -> str:
    cleaned: str = _clean_up(spelling)
    return cleaned.replace(" ", "")


def _read(path: Path) -> list[dict[str, str]]:
    with gzip.open(path, "rt", newline="") as file:
        return list(csv.DictReader(file))


def main(bench: Path) -> None:
    examples_folder = bench / "training-examples" / "v1"
    snapshots, group_of = _snapshots(examples_folder)
    said: dict[tuple[str, str], list[_Said]] = defaultdict(list)
    for word in _read(examples_folder / "answer_words.csv.gz"):
        said[word["clip"], word["person"]].append(_Said(word["text"], float(word["start"]), float(word["end"])))
        group_of[word["person"]] = word["group"]
    assert set(group_of.values()) == {"teaching", "settings"}

    speaker = _fit_speaker_scorer(examples_folder)
    examples: list[_Example] = []
    left_out = collections.Counter[str]()
    for clip in sorted(snapshots):
        heard = pickle.loads((bench / "training-examples-cache" / f"{clip}.pickle").read_bytes())
        words = [
            HeardWord(w["phone"], w["beat"], w["text"], w["start"], w["end"], w["rank"] == 0, w["word_sureness"])
            for w in heard
        ]
        people, rows = _rows_from_the_speaker_scorer(words, snapshots[clip], speaker, group_of, left_out)
        theirs: dict[str, list[list[Spot]]] = defaultdict(list)
        for person, spots in zip(people, rows, strict=True):
            theirs[person].append(spots)
        for person, rows_of_theirs in theirs.items():
            truths = _truths(rows_of_theirs, sorted(said[clip, person], key=lambda s: s.start))
            examples += [
                _Example(spot, truth, group_of[person] == "teaching")
                for spots, row_truths in zip(rows_of_theirs, truths, strict=True)
                for spot, truth in zip(spots, row_truths, strict=True)
            ]
    print(
        "Word scorer rows, as the speaker scorer groups the Fitting clips' turns: "
        f"{sum(left_out.values())} voices left out, {left_out['nobody']} of no person's speech, "
        f"{left_out['both groups']} of teaching and settings people's both"
    )

    teaching = [c.inputs for e in examples if e.teaching for c in e.spot.candidates]
    right = [r for e in examples if e.teaching for r in e.right]
    numbers = _fit(np.array(teaching), np.array(right, dtype=float))
    _print_honesty(examples, numbers)
    whole_voices = _fit_voice_vs_voice(examples_folder, speaker)
    _write(numbers, speaker, whole_voices)


def _snapshot(row: dict[str, str], voiceprint: npt.NDArray[np.float64]) -> "_Snapshot":
    """One row of the training examples' turns as a snapshot, its voiceprint scaled to a length of 1."""
    second = float(row["second_chance"])
    turn = TurnHeard(
        row["phone"],
        float(row["start"]),
        float(row["end"]),
        voiceprint / (np.linalg.norm(voiceprint) or 1.0),
        0.0 if math.isnan(second) else second,
    )
    return _Snapshot(
        turn,
        int(row["beat"]),
        row["final"] == "1",
        row["person"],
        int(row["turn"]),
        float(row["two_chance"]),
        float(row["rise"]),
    )


def _rows_from_the_speaker_scorer(
    words: Sequence[HeardWord],
    snapshots: Sequence["_Snapshot"],
    numbers: SpeakerScorerNumbers,
    group_of: dict[str, str],
    left_out: collections.Counter[str],
) -> tuple[list[str], list[list[Spot]]]:
    """The spots of each voice's row, the voices as the speaker scorer groups one clip's turns beat by beat, as Who
    said it does (spec #709, #714), the rows built and lined up by the app's own code from its finished turns and every
    word heard; with the person each row is taught as, whoever said most of its turns' seconds, as the Answer key tells.
    A voice of no person's speech (noise), or of people of both teaching and settings meetings, is left out of what is
    taught, though its row counts against words in the others as the app's does, so each row is taught or graded on
    one group's meetings, counted in `left_out`. Voices aren't joined whole after a beat: a join renames lines, the
    words picked in a row stay."""
    voice_of = _replay(snapshots, numbers)
    turns: list[tuple[int, RowTurn]] = []
    spoken: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for one in snapshots:
        if not one.final:
            continue
        voice, turn = voice_of[one.number], one.turn
        turns.append((voice, RowTurn(turn.phone, turn.start, turn.end, one.two_at_once, one.rise)))
        spoken[voice][one.person] += turn.seconds
    person_of: dict[int, str] = {}
    for voice, seconds in spoken.items():
        people = [person for person in seconds if person]
        if not people:
            left_out["nobody"] += 1
        elif len({group_of[person] for person in people}) > 1:
            left_out["both groups"] += 1
        else:
            person_of[voice] = max(people, key=lambda person: seconds[person])
    rows = rows_of(words, turns)
    taught = [
        (voice, spots) for voice, spots in zip(rows, spots_of(list(rows.values())), strict=True) if voice in person_of
    ]
    return [person_of[voice] for voice, _ in taught], [spots for _, spots in taught]


def _replay(snapshots: Sequence["_Snapshot"], numbers: SpeakerScorerNumbers) -> dict[int, int]:
    """Each turn's voice, by its number, as Who said it credits a clip's turns, by Temporary voices' own grouping: at
    each beat, every turn going there is grouped with the voices so far at the join dial; then each turn finished at
    the beat is pooled into its voice. A turn's voice is the one it had when finished."""
    voices = TemporaryVoices(())
    voice_of: dict[int, int] = {}
    by_beat: dict[int, list[_Snapshot]] = defaultdict(list)
    for one in snapshots:
        by_beat[one.beat].append(one)
    for beat in sorted(by_beat):
        going = by_beat[beat]
        had = [voice_of.get(one.number) for one in going]
        grouped, _ = voices.group([one.turn for one in going], had, numbers, JOIN_DIAL)
        for one, (voice, _, _) in zip(going, grouped, strict=True):
            voice_of[one.number] = voice
        for one in going:
            if one.final:
                turn = one.turn
                voices.pool(voice_of[one.number], turn.phone, turn.voiceprint, turn.start, turn.end)
    return voice_of


def _truths(rows: Sequence[Sequence[Spot]], said: Sequence[_Said]) -> list[list[tuple[bool, ...]]]:
    """Whether each of each spot's candidates is right, in each of one person's `rows`, from the Answer key, `said`,
    their words: said words matched to spots one to one, across all their rows, as they said each word once however
    many voices they were split into; a spot holding the same word first, nearest first, and of two as near the one
    whose Grid runs heard it most as their top guess, so the copy the app hears best is the right one; a said word left
    then makes "…" right at the nearest spot left; a spot left with neither is "nothing said here"."""
    starts = [s.start for s in said]
    longest = max((s.end - s.start for s in said), default=0.0)
    near: list[tuple[float, float, float, int, int, int]] = []
    for r, spots in enumerate(rows):
        for i, spot in enumerate(spots):
            # Each spelling heard here, cleaned, with the share of Grid runs whose top guess it is (the word scorer's
            # first word input).
            backing: dict[str, float] = {}
            for c in spot.candidates:
                if c.kind is Kind.WORD:
                    key = _key(c.spelling)
                    backing[key] = max(backing.get(key, 0.0), c.input("word_top_guess_share"))
            low = bisect.bisect_left(starts, spot.middle - LIMIT_SECONDS - longest)
            high = bisect.bisect_right(starts, spot.middle + LIMIT_SECONDS)
            for j in range(low, high):
                off = said[j].off_span(spot.middle)
                if off <= LIMIT_SECONDS:
                    # Ordered by -backing, a spelling not heard here last, at 1.
                    ordered = -backing.get(said[j].key, -1.0)
                    near.append((off, ordered, abs(spot.middle - (said[j].start + said[j].end) / 2), r, i, j))
    near.sort()
    truth: dict[tuple[int, int], tuple[Kind, str]] = {}
    matched: set[int] = set()
    for same_word in (True, False):
        for _, ordered, _, r, i, j in near:
            if (r, i) not in truth and j not in matched and (not same_word or ordered <= 0):
                truth[r, i] = (Kind.WORD, said[j].key) if same_word else (Kind.DROWNED, "")
                matched.add(j)
    truths: list[list[tuple[bool, ...]]] = []
    for r, spots in enumerate(rows):
        truths.append([])
        for i, spot in enumerate(spots):
            kind, key = truth.get((r, i), (Kind.NOTHING, ""))
            truths[-1].append(
                tuple(c.kind is kind and (kind is not Kind.WORD or _key(c.spelling) == key) for c in spot.candidates)
            )
    return truths


def _fit(inputs: npt.NDArray[np.float64], labels: npt.NDArray[np.float64]) -> WordScorerNumbers:
    """Logistic regression by Newton's method, each input weighed per spread over its own kind's candidates, with a
    ridge on those weights only; the weights handed back in the inputs' own units."""
    starts = len(KINDS)
    middle, spread = np.zeros(inputs.shape[1]), np.ones(inputs.shape[1])
    for column in range(starts, inputs.shape[1]):
        own = _own_kind(inputs, column)
        middle[column], spread[column] = own.mean(), own.std() or 1.0
    scaled = inputs.copy()
    for column in range(starts, inputs.shape[1]):
        kind_rows = inputs[:, _kind_column(column)] == 1
        scaled[kind_rows, column] = (inputs[kind_rows, column] - middle[column]) / spread[column]
    ridge = np.full(inputs.shape[1], RIDGE)
    ridge[:starts] = 0.0
    weights = np.zeros(inputs.shape[1])
    for _ in range(50):
        chance = 1 / (1 + np.exp(-(scaled @ weights)))
        slope = scaled.T @ (chance - labels) + ridge * weights
        curve = (scaled * (chance * (1 - chance))[:, None]).T @ scaled + np.diag(ridge + 1e-9)
        step = np.linalg.solve(curve, slope)
        weights -= step
        if np.abs(step).max() < 1e-10:
            break
    raw = weights.copy()
    for column in range(starts, inputs.shape[1]):
        raw[column] = weights[column] / spread[column]
        raw[_kind_column(column)] -= weights[column] * middle[column] / spread[column]
    numbers = {name: round(float(v), 4) for name, v in zip(INPUTS, raw, strict=True)}
    return WordScorerNumbers(**numbers, drowned_nudge=WORD_SCORER.drowned_nudge)


def _kind_column(column: int) -> int:
    """The column of the starting point of the kind of candidate the input in `column` is weighed for."""
    return KINDS.index(list(INPUTS.values())[column])


def _own_kind(inputs: npt.NDArray[np.float64], column: int) -> npt.NDArray[np.float64]:
    own: npt.NDArray[np.float64] = inputs[inputs[:, _kind_column(column)] == 1, column]
    return own


def _nce(labels: npt.NDArray[np.float64], chances: npt.NDArray[np.float64]) -> float:
    """Normalised cross-entropy: the share of the uncertainty about the labels that the chances remove (1 is
    perfect, 0 no better than the base rate, below 0 worse)."""
    chances = np.clip(chances, 1e-6, 1 - 1e-6)
    base = labels.mean()
    before = -(base * math.log(base) + (1 - base) * math.log(1 - base))
    after = -np.mean(labels * np.log(chances) + (1 - labels) * np.log(1 - chances))
    return float((before - after) / before)


def _print_honesty(examples: Sequence[_Example], numbers: WordScorerNumbers) -> None:
    """The learned numbers' honesty on the settings meetings, and on the teaching meetings for overfitting; and what
    they would show at the settings meetings' spots."""

    def graded(teaching: bool) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
        right = np.array([r for e in examples if e.teaching is teaching for r in e.right], dtype=float)
        chances = np.array([numbers.chance(c) for e in examples if e.teaching is teaching for c in e.spot.candidates])
        return right, chances

    right, chances = graded(teaching=False)
    print(f"Word scorer, settings meetings: {len(right)} candidates, NCE {_nce(right, chances):.3f}")
    print(f"Word scorer, teaching meetings: NCE {_nce(*graded(teaching=True)):.3f}")
    _print_calibration(right, chances, "candidates")
    shown: dict[str, int] = defaultdict(int)
    settings = [e for e in examples if not e.teaching]
    for example in settings:
        pick = numbers.shown(example.spot)
        truth = next(c.kind for c, r in zip(example.spot.candidates, example.right, strict=True) if r)
        right_pick = example.right[example.spot.candidates.index(pick)]
        shown[_OUTCOMES[pick.kind, truth, right_pick]] += 1
    print(f'Shown at the settings meetings\' {len(settings)} spots, with "…" nudged {numbers.drowned_nudge:+g}:')
    for outcome in dict.fromkeys(_OUTCOMES.values()):
        print(f"  {outcome}: {shown[outcome]}")


# What a reader sees at a spot, by what is shown, what was really said, and whether the shown word is it.
_OUTCOMES = {
    (Kind.WORD, Kind.WORD, True): "right word",
    (Kind.WORD, Kind.WORD, False): "wrong word",
    (Kind.WORD, Kind.DROWNED, False): "wrong word",
    (Kind.WORD, Kind.NOTHING, False): "a word where this person said nothing",
    (Kind.DROWNED, Kind.DROWNED, True): 'honest "…"',
    (Kind.DROWNED, Kind.WORD, False): '"…" for a word heard right',
    (Kind.DROWNED, Kind.NOTHING, False): '"…" where this person said nothing',
    (Kind.NOTHING, Kind.WORD, False): "dropped",
    (Kind.NOTHING, Kind.DROWNED, False): "dropped",
    (Kind.NOTHING, Kind.NOTHING, True): "right nothing",
}


def _write(numbers: WordScorerNumbers, speaker: SpeakerScorerNumbers, whole_voices: VoiceVsVoiceNumbers) -> None:
    """Writes each scorer's numbers into the learned numbers' file in place of those there, its comments and the
    owner's dials, the join dial and the nudge to "…", kept as they are."""
    kept = LEARNED_NUMBERS.read_text()
    for name, made in (("WORD_SCORER", numbers), ("SPEAKER_SCORER", speaker), ("VOICE_VS_VOICE", whole_voices)):
        fields = "".join(f"    {field}={getattr(made, field)!r},\n" for field in made.__dataclass_fields__)
        written = f"{name} = {type(made).__name__}(\n{fields})\n"
        kept, replaced = re.subn(rf"^{name} = \w+\(\n(?:    .*\n)*\)\n", written.replace("\\", r"\\"), kept, flags=re.M)
        assert replaced == 1, f"the learned numbers' file holds {name} once"
    LEARNED_NUMBERS.write_text(kept)


@dataclass(frozen=True)
class _Snapshot:
    """A Diarizer turn as one beat left it, from the training examples: as the scorer hears it, its beat, whether this
    is its last beat (it is finished), who said most of it ("" for nobody: noise), which turn of its clip it is, the
    Diarizer's chance two people talk at once over it, and how far it rises above its Phone's Background noise level
    (as the app's Loudness measured it for the training examples)."""

    turn: TurnHeard
    beat: int
    final: bool
    person: str
    number: int
    two_at_once: float
    rise: float


def _snapshots(examples_folder: Path) -> tuple[dict[str, list[_Snapshot]], dict[str, str]]:
    """Every Diarizer turn as each beat left it, by clip, in the order heard; and each person's group."""
    voiceprints = np.load(examples_folder / "voiceprints.npz")["voiceprints"].astype(float)
    clips: dict[str, list[_Snapshot]] = defaultdict(list)
    group_of: dict[str, str] = {}
    for at, row in enumerate(_read(examples_folder / "turns.csv.gz")):
        clips[row["clip"]].append(_snapshot(row, voiceprints[at]))
        if row["person"]:
            group_of[row["person"]] = row["group"]
    return clips, group_of


def _fit_speaker_scorer(examples_folder: Path) -> SpeakerScorerNumbers:
    """The speaker scorer's numbers, fitted on the teaching meetings' comparisons; prints its honesty."""
    clips, group_of = _snapshots(examples_folder)
    inputs: list[npt.NDArray[np.float64]] = []
    labels: list[bool] = []
    teaching: list[bool] = []
    jobs: list[int] = []
    for clip, snapshots in sorted(clips.items()):
        for job, made, same, group_name in _comparisons(clip, snapshots, group_of):
            inputs.append(made)
            labels.append(same)
            teaching.append(group_name == "teaching")
            jobs.append(job)
    x, y, taught, job_of = np.array(inputs), np.array(labels, dtype=float), np.array(teaching), np.array(jobs)
    start, weights = _fit_logistic(x[taught], y[taught])
    numbers = SpeakerScorerNumbers(round(start, 4), *(round(float(w), 4) for w in weights))
    chances = np.array([numbers.chance(row) for row in x])
    held = ~taught
    print(f"Speaker scorer: {len(y)} comparisons, {int(taught.sum())} teaching, {int(held.sum())} settings")
    print(f"Speaker scorer, settings meetings: NCE {_nce(y[held], chances[held]):.3f}")
    print(f"Speaker scorer, teaching meetings: NCE {_nce(y[taught], chances[taught]):.3f}")
    for job, name in ((0, "a turn against a voice so far"), (1, "two Phones' turns at the same moment")):
        here = held & (job_of == job)
        print(f"Speaker scorer AUC, settings meetings, {name}: {_auc(y[here], chances[here]):.3f}")
    _print_calibration(y[held], chances[held], "comparisons")
    print(f"Speaker scorer numbers: {numbers}")
    return numbers


def _comparisons(
    clip: str, snapshots: Sequence[_Snapshot], group_of: dict[str, str]
) -> list[tuple[int, npt.NDArray[np.float64], bool, str]]:
    """Every comparison the training examples make in one clip (research/training_examples/make.py), each as its job,
    the scorer's inputs, whether its two sides are one person's, and the group it is taught or graded in: each turn
    snapshot against each person's finished turns heard before it, pooled; and two Phones' turns growing at one beat
    that overlap. A comparison whose two sides are of different groups is left out, so no person is in both."""
    finals = [one for one in snapshots if one.final]
    made: list[tuple[int, npt.NDArray[np.float64], bool, str]] = []
    for one in snapshots:
        known = [f for f in finals if f.turn.end <= one.turn.start and f.beat <= one.beat]
        if not known:
            continue
        rooms = _rooms(known)
        for person, pooled in _pools(known).items():
            group = group_of[person]
            if one.person and group_of[one.person] != group:
                continue
            made.append((0, turn_vs_voice(one.turn, pooled, rooms), one.person == person, group))
    by_beat: dict[int, list[_Snapshot]] = defaultdict(list)
    for one in snapshots:
        by_beat[one.beat].append(one)
    noise_group = "settings" if zlib.crc32(clip.encode()) % 4 == 0 else "teaching"
    for beat, here in by_beat.items():
        rooms = _rooms([f for f in finals if f.beat < beat])
        for at, a in enumerate(here):
            for b in here[at + 1 :]:
                if a.turn.phone == b.turn.phone or min(a.turn.end, b.turn.end) <= max(a.turn.start, b.turn.start):
                    continue
                groups = {group_of[one.person] for one in (a, b) if one.person}
                if len(groups) > 1:
                    continue
                same = bool(a.person) and a.person == b.person
                made.append((1, turn_vs_turn(a.turn, b.turn, rooms), same, groups.pop() if groups else noise_group))
    return made


def _rooms(known: Sequence[_Snapshot]) -> dict[str, npt.NDArray[np.float64]]:
    """Each Phone's room, from the finished turns `known`, as the app knows it."""
    heard: dict[str, list[npt.NDArray[np.float64]]] = defaultdict(list)
    for one in known:
        heard[one.turn.phone].append(one.turn.voiceprint)
    return rooms_of({phone: (np.sum(prints, axis=0), len(prints)) for phone, prints in heard.items()})


def _pools(known: Sequence[_Snapshot]) -> dict[str, VoiceHeard]:
    """Each person's finished turns, pooled as a Temporary voice pools its own."""
    theirs: dict[str, list[_Snapshot]] = defaultdict(list)
    for one in known:
        if one.person:
            theirs[one.person].append(one)
    return {
        person: VoiceHeard(
            np.sum([one.turn.voiceprint for one in pooled], axis=0),
            collections.Counter(one.turn.phone for one in pooled),
            sum(one.turn.seconds for one in pooled),
            max(one.turn.end for one in pooled),
        )
        for person, pooled in theirs.items()
    }


def _fit_logistic(
    inputs: npt.NDArray[np.float64], labels: npt.NDArray[np.float64]
) -> tuple[float, npt.NDArray[np.float64]]:
    """Logistic regression by Newton's method, each input weighed per spread, with a ridge on those weights only; the
    starting point and weights handed back in the inputs' own units."""
    middle, spread = inputs.mean(axis=0), inputs.std(axis=0)
    spread[spread == 0] = 1.0
    scaled = np.hstack([np.ones((len(inputs), 1)), (inputs - middle) / spread])
    ridge = np.full(scaled.shape[1], RIDGE)
    ridge[0] = 0.0
    weights = np.zeros(scaled.shape[1])
    for _ in range(50):
        chance = 1 / (1 + np.exp(-(scaled @ weights)))
        slope = scaled.T @ (chance - labels) + ridge * weights
        curve = (scaled * (chance * (1 - chance))[:, None]).T @ scaled + np.diag(ridge + 1e-9)
        step = np.linalg.solve(curve, slope)
        weights -= step
        if np.abs(step).max() < 1e-10:
            break
    raw = weights[1:] / spread
    return float(weights[0] - raw @ middle), raw


def _fit_voice_vs_voice(examples_folder: Path, speaker: SpeakerScorerNumbers) -> VoiceVsVoiceNumbers:
    """The voice-vs-voice question's numbers (#715, prototype #704): each clip replayed through the speaker scorer's
    grouping at the join dial, with `speaker`'s numbers; every two of its voices at the end that each hold
    WHOLE_VOICE_SECONDS, never heard at once on one Phone, are one comparison, the same person if the person who said
    most of each is one; taught on the teaching meetings, by the smaller voice's person, alone. Prints its honesty on
    the settings meetings."""
    clips, group_of = _snapshots(examples_folder)
    likeness: list[float] = []
    labels: list[bool] = []
    teaching: list[bool] = []
    for snapshots in clips.values():
        for alike, same, group_name in _whole_voice_pairs(snapshots, group_of, speaker):
            likeness.append(alike)
            labels.append(same)
            teaching.append(group_name == "teaching")
    x, y, taught = np.array(likeness)[:, None], np.array(labels, dtype=float), np.array(teaching)
    start, weights = _fit_logistic(x[taught], y[taught])
    numbers = VoiceVsVoiceNumbers(round(start, 4), round(float(weights[0]), 4))
    chances = np.array([numbers.chance(float(alike)) for alike in x[:, 0]])
    held = ~taught
    print(f"Voice vs. voice: {len(y)} pairs of whole voices, {int(taught.sum())} teaching, {int(held.sum())} settings")
    print(
        f"Voice vs. voice, settings meetings: NCE {_nce(y[held], chances[held]):.3f}, AUC {_auc(y[held], chances[held]):.3f}"
    )
    print(f"Voice vs. voice, teaching meetings: NCE {_nce(y[taught], chances[taught]):.3f}")
    _print_calibration(y[held], chances[held], "pairs")
    print(f"Voice vs. voice numbers: {numbers}")
    return numbers


def _whole_voice_pairs(
    snapshots: Sequence[_Snapshot], group_of: dict[str, str], speaker: SpeakerScorerNumbers
) -> list[tuple[float, bool, str]]:
    """One clip replayed through the grouping at the join dial, as Who said it groups each beat's turns: each two of
    its voices at the end that each hold WHOLE_VOICE_SECONDS and were never heard at once on one Phone, as how alike
    they sound as whole voices, whether the person who said most of each is one, and the smaller one's person's
    group. A voice mostly noise is left out."""
    voice_of = _replay(snapshots, speaker)
    pooled: dict[int, list[_Snapshot]] = defaultdict(list)
    finished = [one for one in snapshots if one.final]
    for one in finished:
        pooled[voice_of[one.number]].append(one)
    rooms = _rooms(finished)
    whole = {
        voice: turns for voice, turns in pooled.items() if sum(t.turn.seconds for t in turns) >= WHOLE_VOICE_SECONDS
    }
    pairs: list[tuple[float, bool, str]] = []
    for voice, turns in whole.items():
        for other, others in whole.items():
            if other <= voice or any(
                a.turn.phone == b.turn.phone and min(a.turn.end, b.turn.end) > max(a.turn.start, b.turn.start)
                for a in turns
                for b in others
            ):
                continue
            mine, theirs = _main_person(turns), _main_person(others)
            if not mine or not theirs:
                continue
            smaller = mine if _seconds(turns) <= _seconds(others) else theirs
            pairs.append((voice_vs_voice(_pooled(turns), _pooled(others), rooms), mine == theirs, group_of[smaller]))
    return pairs


def _seconds(turns: Sequence[_Snapshot]) -> float:
    return sum(one.turn.seconds for one in turns)


def _main_person(turns: Sequence[_Snapshot]) -> str:
    """Who said the most of `turns`, "" for noise."""
    said: dict[str, float] = defaultdict(float)
    for one in turns:
        said[one.person] += one.turn.seconds
    return max(said, key=lambda person: said[person])


def _pooled(turns: Sequence[_Snapshot]) -> VoiceHeard:
    """`turns`, finished, pooled as a Temporary voice pools its own."""
    return VoiceHeard(
        np.sum([one.turn.voiceprint for one in turns], axis=0),
        collections.Counter(one.turn.phone for one in turns),
        sum(one.turn.seconds for one in turns),
        max(one.turn.end for one in turns),
    )


def _print_calibration(right: npt.NDArray[np.float64], chances: npt.NDArray[np.float64], what: str) -> None:
    print("Chance given against how often it is right, settings meetings:")
    edges = np.linspace(0, 1, 11)
    for low, high in zip(edges[:-1], edges[1:], strict=True):
        here = (chances >= low) & ((chances < high) if high < 1 else (chances <= high))
        if here.any():
            print(
                f"  {low:.1f}-{high:.1f}: {here.sum():6d} {what}, chance {chances[here].mean():.3f}, "
                f"right {right[here].mean():.3f}"
            )


def _auc(labels: npt.NDArray[np.float64], chances: npt.NDArray[np.float64]) -> float:
    """The chance a same-person pair is given a higher chance than a different-person one, ties counting half."""
    _, inverse, counts = np.unique(chances, return_inverse=True, return_counts=True)
    ends = np.cumsum(counts)
    ranks = ((ends - counts + 1 + ends) / 2)[inverse]
    same = labels == 1
    return float((ranks[same].sum() - same.sum() * (same.sum() + 1) / 2) / (same.sum() * (~same).sum()))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
