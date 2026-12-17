"""Fits the speaker scorer, the voice-vs-voice question and the word scorer to the Training set's training examples in
the Mac's Benchmark folder, labelled from the Reference alone and taught only on the Training set's meetings not in the
Validation set, and writes their learned numbers into the source. Prints each one's honesty on the Validation set, and
apart for Clips where 2 to 4 Speakers talk and where more do."""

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
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import numpy.typing as npt
from chime_utils.text_norm.whisper_like import EnglishTextNormalizer

from voicewell.transcript.learned_numbers import CLUSTERING_THRESHOLD, WORD_SCORER
from voicewell.transcript.speaker_scorer import (
    WHOLE_VOICE_SECONDS,
    SpeakerScorerNumbers,
    TurnHeard,
    VoiceHeard,
    VoiceVsVoiceNumbers,
    turn_vs_turn,
    turn_vs_voice,
    voice_vs_voice,
)
from voicewell.transcript.voices import Voices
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

# The training examples scripts/make-training-examples makes: v3 is v2 (which added Clips where 2 to 4 Speakers talk,
# #945) in the glossary's words.
EXAMPLES_VERSION = "v3"
LEARNED_NUMBERS = Path(__file__).resolve().parent.parent / "src" / "voicewell" / "transcript" / "learned_numbers.py"
# How far, in seconds, a candidate's middle may lie outside its Reference word's span and still be right (#699).
LIMIT_SECONDS = 0.15
# How hard each input's weight, per spread of the input, is pulled toward 0 (prototype #702).
RIDGE = 1.0
KINDS = (Kind.WORD, Kind.NOTHING, Kind.DROWNED)
# Spellings are cleaned as the Benchmark cleans them, so a word is right here exactly when the Benchmark counts it right.
_clean_up = EnglishTextNormalizer()


@dataclass(frozen=True)
class _Said:
    """One Reference word, its spelling cleaned."""

    key: str
    start: float
    end: float

    def off_span(self, middle: float) -> float:
        return max(0.0, self.start - middle, middle - self.end)


@dataclass(frozen=True)
class _Example:
    """One spot of a person's row, whether each of its candidates is right, and whether it teaches or grades."""

    spot: Spot
    right: tuple[bool, ...]
    trained_on: bool
    small: bool


def _key(spelling: str) -> str:
    cleaned: str = _clean_up(spelling)
    return cleaned.replace(" ", "")


def _read(path: Path) -> list[dict[str, str]]:
    with gzip.open(path, "rt", newline="") as file:
        return list(csv.DictReader(file))


def main(benchmark_folder: Path) -> None:
    examples_folder = benchmark_folder / "training-examples" / EXAMPLES_VERSION
    snapshots, group_of = _snapshots(examples_folder)
    said: dict[tuple[str, str], list[_Said]] = defaultdict(list)
    for word in _read(examples_folder / "reference_words.csv.gz"):
        said[word["clip"], word["person"]].append(_Said(word["text"], float(word["start"]), float(word["end"])))
        group_of[word["person"]] = word["group"]
    assert set(group_of.values()) == {"training", "validation"}
    few_speaker_clips = _few_speaker_clips(said)

    speaker = _fit_speaker_scorer(examples_folder, few_speaker_clips)
    examples: list[_Example] = []
    left_out = collections.Counter[str]()
    for clip in sorted(snapshots):
        heard = pickle.loads((benchmark_folder / "training-set-heard-words" / f"{clip}.pickle").read_bytes())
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
                _Example(spot, truth, group_of[person] == "training", clip in few_speaker_clips)
                for spots, row_truths in zip(rows_of_theirs, truths, strict=True)
                for spot, truth in zip(spots, row_truths, strict=True)
            ]
    print(
        "Word scorer rows, as the speaker scorer groups the Training set's turns: "
        f"{sum(left_out.values())} voices left out, {left_out['nobody']} of no person's speech, "
        f"{left_out['both groups']} of training and validation people's both"
    )

    trained_on = [c.inputs for e in examples if e.trained_on for c in e.spot.candidates]
    right = [r for e in examples if e.trained_on for r in e.right]
    numbers = _fit(np.array(trained_on), np.array(right, dtype=float))
    _print_honesty(examples, numbers)
    whole_voices = _fit_voice_vs_voice(examples_folder, speaker, few_speaker_clips)
    _print_clustering_thresholds(snapshots, group_of, few_speaker_clips, speaker, whole_voices)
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
    """Each taught row's person, whoever said most of it, and its spots, as the app builds one clip's rows. A row of
    noise, or of people from both training and validation meetings, is counted in `left_out` and not taught."""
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
    """Each turn's voice, by the turn's number, as Who said it groups one clip's turns beat by beat at today's
    Clustering threshold, merging no whole voices: the voice it had when finished."""
    voice_of: dict[int, int] = {}
    for _ in _beats(snapshots, numbers, CLUSTERING_THRESHOLD, voice_of):
        pass
    return voice_of


def _replay_merging(
    snapshots: Sequence["_Snapshot"], numbers: SpeakerScorerNumbers, threshold: float, whole_voices: VoiceVsVoiceNumbers
) -> dict[int, int]:
    """Each turn's voice, by its number, as Who said it groups one clip's turns beat by beat at Clustering threshold
    `threshold`, merging whole voices by `whole_voices` after each beat: the voice that holds it in the end."""
    voice_of: dict[int, int] = {}
    for voices, end in _beats(snapshots, numbers, threshold, voice_of):
        merged = {merged: into for merged, into, _ in voices.merge(end, whole_voices, threshold)}
        for number, voice in voice_of.items():
            while voice in merged:
                voice = merged[voice]
            voice_of[number] = voice
    return voice_of


def _beats(
    snapshots: Sequence["_Snapshot"], numbers: SpeakerScorerNumbers, threshold: float, voice_of: dict[int, int]
) -> Iterator[tuple[Voices, float]]:
    """Groups one clip's turns beat by beat at Clustering threshold `threshold`, keeping each turn's voice in `voice_of`
    by its number; after each beat, hands over the voices and when the beat's last turn ends, for merges to renumber."""
    voices = Voices(())
    by_beat: dict[int, list[_Snapshot]] = defaultdict(list)
    for one in snapshots:
        by_beat[one.beat].append(one)
    for beat in sorted(by_beat):
        going = by_beat[beat]
        had = [voice_of.get(one.number) for one in going]
        grouped, _ = voices.group([one.turn for one in going], had, numbers, threshold)
        for one, (voice, _, _) in zip(going, grouped, strict=True):
            voice_of[one.number] = voice
        for one in going:
            if one.final:
                turn = one.turn
                voices.pool(voice_of[one.number], turn.phone, turn.voiceprint, turn.start, turn.end)
        yield voices, max(one.turn.end for one in going)


# The Clustering thresholds the fitting script tries, each replaying every clip as Who said it does, merges of whole
# voices too.
THRESHOLDS_TRIED = (0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95)


@dataclass
class _Tally:
    """At one Clustering threshold and one size of table, the Validation set's people's speech, in seconds: all of it,
    shown under someone else's voice, and outside each one's main voice; the whole voices they are the main person of,
    and how many of them there are."""

    seconds: float = 0.0
    under_someone_else: float = 0.0
    outside_main_voice: float = 0.0
    whole_voices: int = 0
    people: int = 0


def _print_clustering_thresholds(
    clips: dict[str, list["_Snapshot"]],
    group_of: dict[str, str],
    few_speaker_clips: set[str],
    speaker: SpeakerScorerNumbers,
    whole_voices: VoiceVsVoiceNumbers,
) -> None:
    """Prints, per Clustering threshold tried, with 2 to 4 speakers and with more apart, the Validation set's people's speech
    under someone else's voice, outside their own main voice, and how many whole voices each is the main person of."""
    print(f"Clustering thresholds, today's {CLUSTERING_THRESHOLD}; Validation set's people, merging whole voices too:")
    for threshold in THRESHOLDS_TRIED:
        tally = {True: _Tally(), False: _Tally()}
        for clip, snapshots in clips.items():
            voice_of = _replay_merging(snapshots, speaker, threshold, whole_voices)
            said: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
            for one in snapshots:
                if one.final:
                    said[voice_of[one.number]][one.person] += one.turn.seconds
            main_of = {voice: max(people, key=lambda person: people[person]) for voice, people in said.items()}
            here = tally[clip in few_speaker_clips]
            validation = {one.person for one in snapshots if one.person and group_of[one.person] == "validation"}
            for person in validation:
                theirs = {voice: seconds[person] for voice, seconds in said.items() if seconds.get(person)}
                if not theirs:
                    continue
                here.seconds += sum(theirs.values())
                here.under_someone_else += sum(seconds for voice, seconds in theirs.items() if main_of[voice] != person)
                here.outside_main_voice += sum(theirs.values()) - max(theirs.values())
                here.whole_voices += sum(
                    1
                    for voice, seconds in said.items()
                    if main_of[voice] == person and sum(seconds.values()) >= WHOLE_VOICE_SECONDS
                )
                here.people += 1
        for small, counted in tally.items():
            if counted.people:
                print(
                    f"  threshold {threshold:.2f}, {'2 to 4 speakers' if small else 'more speakers'}: "
                    f"{100 * counted.under_someone_else / counted.seconds:.1f}% under someone else, "
                    f"{100 * counted.outside_main_voice / counted.seconds:.1f}% outside their main voice, "
                    f"{counted.whole_voices / counted.people:.2f} whole voices each ({counted.people} people)"
                )


def _truths(rows: Sequence[Sequence[Spot]], said: Sequence[_Said]) -> list[list[tuple[bool, ...]]]:
    """Whether each spot's candidates are right, in one person's rows, from their Reference words: each word said once
    is right at one spot only, as its word if heard there, else as "…"; a spot with no word is "nothing said here"."""
    starts = [s.start for s in said]
    longest = max((s.end - s.start for s in said), default=0.0)
    near: list[tuple[float, float, float, int, int, int]] = []
    for r, spots in enumerate(rows):
        for i, spot in enumerate(spots):
            # Of two spots as near, the one whose Grid runs heard the word most as their top guess is right.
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
                    # A spelling not heard here sorts last.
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
    """The word scorer's numbers that best tell right candidates from wrong in `labels`, in the inputs' own units."""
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
    """Prints the numbers' honesty on the Validation set, and on the meetings it was taught on to show overfitting, and
    what a reader would see at the Validation set's spots."""

    def graded(trained_on: bool) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
        right = np.array([r for e in examples if e.trained_on is trained_on for r in e.right], dtype=float)
        chances = np.array(
            [numbers.chance(c) for e in examples if e.trained_on is trained_on for c in e.spot.candidates]
        )
        return right, chances

    right, chances = graded(trained_on=False)
    print(f"Word scorer, Validation set: {len(right)} candidates, NCE {_nce(right, chances):.3f}")
    print(f"Word scorer, meetings taught on: NCE {_nce(*graded(trained_on=True)):.3f}")
    small = np.array([e.small for e in examples if not e.trained_on for _ in e.spot.candidates], dtype=bool)
    _print_by_table_size("Word scorer", right, chances, small, "candidates")
    _print_calibration(right, chances, "candidates")
    shown: dict[str, int] = defaultdict(int)
    validation = [e for e in examples if not e.trained_on]
    for example in validation:
        pick = numbers.shown(example.spot)
        truth = next(c.kind for c, r in zip(example.spot.candidates, example.right, strict=True) if r)
        right_pick = example.right[example.spot.candidates.index(pick)]
        shown[_OUTCOMES[pick.kind, truth, right_pick]] += 1
    print(f'Shown at the Validation set\' {len(validation)} spots, with "…" nudged {numbers.drowned_nudge:+g}:')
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
    """Replaces each scorer's numbers in the learned numbers' file, leaving its comments and the owner's picks as they
    are."""
    kept = LEARNED_NUMBERS.read_text()
    for name, made in (("WORD_SCORER", numbers), ("SPEAKER_SCORER", speaker), ("VOICE_VS_VOICE", whole_voices)):
        fields = "".join(f"    {field}={getattr(made, field)!r},\n" for field in made.__dataclass_fields__)
        written = f"{name} = {type(made).__name__}(\n{fields})\n"
        kept, replaced = re.subn(rf"^{name} = \w+\(\n(?:    .*\n)*\)\n", written.replace("\\", r"\\"), kept, flags=re.M)
        assert replaced == 1, f"the learned numbers' file holds {name} once"
    LEARNED_NUMBERS.write_text(kept)


@dataclass(frozen=True)
class _Snapshot:
    """A Turn as one beat left it, from the training examples. `person` is who said most of it, "" for noise;
    `final` means the turn is finished; `rise` is how far it rises above its Phone's Background noise level."""

    turn: TurnHeard
    beat: int
    final: bool
    person: str
    number: int
    two_at_once: float
    rise: float


def _snapshots(examples_folder: Path) -> tuple[dict[str, list[_Snapshot]], dict[str, str]]:
    """Every Turn as each beat left it, by clip, in the order heard; and each person's group."""
    voiceprints = np.load(examples_folder / "voiceprints.npz")["voiceprints"].astype(float)
    clips: dict[str, list[_Snapshot]] = defaultdict(list)
    group_of: dict[str, str] = {}
    for at, row in enumerate(_read(examples_folder / "turns.csv.gz")):
        clips[row["clip"]].append(_snapshot(row, voiceprints[at]))
        if row["person"]:
            group_of[row["person"]] = row["group"]
    return clips, group_of


def _fit_speaker_scorer(examples_folder: Path, few_speaker_clips: set[str]) -> SpeakerScorerNumbers:
    """The speaker scorer's numbers, fitted on the comparisons in the meetings it is taught on; prints its honesty."""
    clips, group_of = _snapshots(examples_folder)
    made, small_of = _made_at_each_table(
        dict(sorted(clips.items())), few_speaker_clips, lambda clip, snapshots: _comparisons(clip, snapshots, group_of)
    )
    x, y = np.array([inputs for _, inputs, _, _ in made]), np.array([same for _, _, same, _ in made], dtype=float)
    taught = np.array([group_name == "training" for _, _, _, group_name in made])
    job_of = np.array([job for job, _, _, _ in made])
    start, weights = _fit_logistic(x[taught], y[taught])
    numbers = SpeakerScorerNumbers(round(start, 4), *(round(float(w), 4) for w in weights))
    chances = np.array([numbers.chance(row) for row in x])
    held = ~taught
    print(f"Speaker scorer: {len(y)} comparisons, {int(taught.sum())} training, {int(held.sum())} validation")
    print(f"Speaker scorer, Validation set: NCE {_nce(y[held], chances[held]):.3f}")
    print(f"Speaker scorer, meetings taught on: NCE {_nce(y[taught], chances[taught]):.3f}")
    for job, name in ((0, "a turn against a voice so far"), (1, "two Phones' turns at the same moment")):
        here = held & (job_of == job)
        print(f"Speaker scorer AUC, Validation set, {name}: {_auc(y[here], chances[here]):.3f}")
        _print_by_table_size(f"Speaker scorer, {name}", y[here], chances[here], small_of[here], "comparisons")
    _print_calibration(y[held], chances[held], "comparisons")
    print(f"Speaker scorer numbers: {numbers}")
    return numbers


def _comparisons(
    clip: str, snapshots: Sequence[_Snapshot], group_of: dict[str, str]
) -> list[tuple[int, npt.NDArray[np.float64], bool, str]]:
    """Every comparison in one clip, each as its job, the scorer's inputs, whether both sides are one person's, and the
    group it is taught or graded in. A comparison across the two groups is left out, so no person is in both."""
    finals = [one for one in snapshots if one.final]
    made: list[tuple[int, npt.NDArray[np.float64], bool, str]] = []
    for one in snapshots:
        known = [f for f in finals if f.turn.end <= one.turn.start and f.beat <= one.beat]
        if not known:
            continue
        for person, pooled in _pools(known).items():
            group = group_of[person]
            if one.person and group_of[one.person] != group:
                continue
            made.append((0, turn_vs_voice(one.turn, pooled), one.person == person, group))
    by_beat: dict[int, list[_Snapshot]] = defaultdict(list)
    for one in snapshots:
        by_beat[one.beat].append(one)
    noise_group = "validation" if zlib.crc32(clip.encode()) % 4 == 0 else "training"
    for here in by_beat.values():
        for at, a in enumerate(here):
            for b in here[at + 1 :]:
                if a.turn.phone == b.turn.phone or min(a.turn.end, b.turn.end) <= max(a.turn.start, b.turn.start):
                    continue
                groups = {group_of[one.person] for one in (a, b) if one.person}
                if len(groups) > 1:
                    continue
                same = bool(a.person) and a.person == b.person
                made.append((1, turn_vs_turn(a.turn, b.turn), same, groups.pop() if groups else noise_group))
    return made


def _pools(known: Sequence[_Snapshot]) -> dict[str, VoiceHeard]:
    """Each person's finished turns, pooled as a Voice pools its own."""
    theirs: dict[str, list[_Snapshot]] = defaultdict(list)
    for one in known:
        if one.person:
            theirs[one.person].append(one)
    return {
        person: VoiceHeard(
            np.sum([one.turn.voiceprint for one in pooled], axis=0),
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


def _fit_voice_vs_voice(
    examples_folder: Path, speaker: SpeakerScorerNumbers, few_speaker_clips: set[str]
) -> VoiceVsVoiceNumbers:
    """The voice-vs-voice question's numbers, taught on pairs of whole voices; prints its honesty on the Validation
    set."""
    clips, group_of = _snapshots(examples_folder)
    made, small_of = _made_at_each_table(
        clips, few_speaker_clips, lambda _, snapshots: _whole_voice_pairs(snapshots, group_of, speaker)
    )
    x, y = np.array([alike for alike, _, _ in made])[:, None], np.array([same for _, same, _ in made], dtype=float)
    taught = np.array([group_name == "training" for _, _, group_name in made])
    start, weights = _fit_logistic(x[taught], y[taught])
    numbers = VoiceVsVoiceNumbers(round(start, 4), round(float(weights[0]), 4))
    chances = np.array([numbers.chance(float(alike)) for alike in x[:, 0]])
    held = ~taught
    print(
        f"Voice vs. voice: {len(y)} pairs of whole voices, {int(taught.sum())} training, {int(held.sum())} validation"
    )
    print(
        f"Voice vs. voice, Validation set: NCE {_nce(y[held], chances[held]):.3f}, AUC {_auc(y[held], chances[held]):.3f}"
    )
    print(f"Voice vs. voice, meetings taught on: NCE {_nce(y[taught], chances[taught]):.3f}")
    _print_by_table_size("Voice vs. voice", y[held], chances[held], small_of[held], "pairs")
    _print_calibration(y[held], chances[held], "pairs")
    print(f"Voice vs. voice numbers: {numbers}")
    return numbers


def _whole_voice_pairs(
    snapshots: Sequence[_Snapshot], group_of: dict[str, str], speaker: SpeakerScorerNumbers
) -> list[tuple[float, bool, str]]:
    """Each pair of whole voices one clip ends with, never heard at once on one Phone, as how alike they sound, whether
    one person said most of both, and the smaller one's group. A voice mostly noise is left out."""
    voice_of = _replay(snapshots, speaker)
    pooled: dict[int, list[_Snapshot]] = defaultdict(list)
    finished = [one for one in snapshots if one.final]
    for one in finished:
        pooled[voice_of[one.number]].append(one)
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
            pairs.append((voice_vs_voice(_pooled(turns), _pooled(others)), mine == theirs, group_of[smaller]))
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
    """`turns`, finished, pooled as a Voice pools its own."""
    return VoiceHeard(
        np.sum([one.turn.voiceprint for one in turns], axis=0),
        sum(one.turn.seconds for one in turns),
        max(one.turn.end for one in turns),
    )


# How many speakers a Clip of few speakers has, fewest and most: an unmeasured starting value (spec #944).
FEW_SPEAKERS = (2, 4)


def few_speakers(people: int, talk: Iterable[tuple[str, float]]) -> bool:
    """Whether a table `people` sit at has few speakers: 2 to 4 people, one of whom says over half the talk, `talk`
    being each stretch of it as its talker and its seconds."""
    seconds: dict[str, float] = {}
    for talker, said in talk:
        seconds[talker] = seconds.get(talker, 0.0) + said
    fewest, most = FEW_SPEAKERS
    return fewest <= people <= most and 2 * max(seconds.values(), default=0.0) > sum(seconds.values())


def _few_speaker_clips(said: dict[tuple[str, str], list[_Said]]) -> set[str]:
    """Which clips 2 to 4 speakers talk in, by each person's Reference words in each clip."""
    talk: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for (clip, person), words in said.items():
        talk[clip] += [(person, word.end - word.start) for word in words]
    # The training examples don't keep who sat silent; in the Training set they sit only at tables of over 4 talkers.
    return {clip for clip, theirs in talk.items() if few_speakers(len({person for person, _ in theirs}), theirs)}


def _made_at_each_table[T](
    clips: dict[str, list[_Snapshot]], few_speaker_clips: set[str], made_of: Callable[[str, list[_Snapshot]], list[T]]
) -> tuple[list[T], npt.NDArray[np.bool_]]:
    """What `made_of` makes of each clip in turn, and whether each has 2 to 4 speakers."""
    made: list[T] = []
    small: list[bool] = []
    for clip, snapshots in clips.items():
        here = made_of(clip, snapshots)
        made += here
        small += [clip in few_speaker_clips] * len(here)
    return made, np.array(small, dtype=bool)


def _print_by_table_size(
    what: str,
    right: npt.NDArray[np.float64],
    chances: npt.NDArray[np.float64],
    small: npt.NDArray[np.bool_],
    counted: str,
) -> None:
    """Prints the honesty, on the Validation set, of the `chances` given to what `right` says is right, apart for Clips
    where 2 to 4 speakers talk and where more do, `small` telling which."""
    for name, here in (("2 to 4 speakers", small), ("more speakers", ~small)):
        if not here.any() or len(set(right[here])) < 2:
            print(f"{what}, Validation set, {name}: {int(here.sum())} {counted}, too few to grade")
            continue
        print(
            f"{what}, Validation set, {name}: {int(here.sum())} {counted}, NCE {_nce(right[here], chances[here]):.3f}, "
            f"AUC {_auc(right[here], chances[here]):.3f}, chance {chances[here].mean():.3f}, "
            f"right {right[here].mean():.3f}"
        )


def _print_calibration(right: npt.NDArray[np.float64], chances: npt.NDArray[np.float64], what: str) -> None:
    print("Chance given against how often it is right, Validation set:")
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
