"""Makes Test clips on the Mac, keeps their set on the Home shelf and records it in its language's Bench material. With
nothing asked, AI Hub 464's Typical tables, one-person stretches with word times from a forced aligner; with
`small-table <code> [fitting]`, that language's Small tables, joined to its Test or Fitting clip set in place of any it
held. Run by hand as scripts/make-test-clips; it rents nothing."""

import hashlib
import io
import json
import os
import re
import shutil
import sys
import xml.etree.ElementTree as ElementTree
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path, PurePosixPath
from typing import Any

import numpy as np
import pyroomacoustics as pra
import soundfile
import torch
import torchaudio
from scipy.signal import lfilter, resample_poly
from transformers import AutoModelForCTC, AutoProcessor

from voicewell import languages
from voicewell.bench.language_material import MATERIAL, BenchMaterial
from voicewell.bench.stopped import Stopped
from voicewell.bench.remaking import HomeShelfSettings
from voicewell.bench.timed_turns import SMALL_TABLE_PEOPLE, Turn, Word
from voicewell.bench.translation.transcripts import aihub_turn
from voicewell.home_shelf import HomeShelf
from voicewell.home_shelf.adapter import BENCH_FOLDER, TigrisHomeShelf
from voicewell.played_table import SimulatedPhone
from voicewell.settings import read_settings

COLLECTION = "aihub-464"
SOURCE = Path("sources") / COLLECTION
# The language the debates are said in, as the Bench material whose Test meetings come from them says.
SPOKEN = BenchMaterial(MATERIAL).said_in(COLLECTION)
SOURCE_RATE = 16_000
PHONE_RATE = 48_000
FORMAT = "test clip set 3"
SETS = "test-clip-sets/"
DESCRIPTION = "set.json"
SITUATION = "Typical table"
SEED = 20261215
# The least that gives a useful first reading (spec #907's Appetite): 15, as many as scripts/bench remake hears of
# each situation, about 35 GPU minutes at 112 s a clip, well inside one GPU's 2 hours.
CLIPS = 15
# A stretch is the first whole turns of one speaker's run reaching this long; AI Hub's turns are sentence-sized.
STRETCH_SECONDS = 30.0
CLIP_SECONDS = 120.0
# Each a starting value, unmeasured; the rest of the room is the English Typical table's.
PEOPLE = (3, 4)
BETWEEN_STRETCHES_SECONDS = (-0.5, 1.5)
FIRST_AT_SECONDS = 0.5
LAST_HEARD_FOR_SECONDS = 1.0
RECIPE: dict[str, Any] = {
    "scenario": SITUATION,
    "seed": SEED,
    "clips": CLIPS,
    "clip_seconds": CLIP_SECONDS,
    "source": COLLECTION,
    "stretch_seconds": STRETCH_SECONDS,
    "people": list(PEOPLE),
    "between_stretches_seconds": list(BETWEEN_STRETCHES_SECONDS),
    "phones": [6, 8],
    "room_metres": [[5.0, 8.0], [4.0, 6.0], [2.5, 3.2]],
    "reverberation_seconds": [0.3, 0.5],
    "talker_level_db": [-4.0, 4.0],
    "room_noise_db": [-45.0, -35.0],
    "phone_sensitivity_db": [-3.0, 3.0],
    "phone_hiss_dbfs": [-75.0, -65.0],
    "phone_offset_seconds": [-0.08, 0.21],
    "phone_drift_ppm": [-100.0, 100.0],
    "timing_check_round_trip_seconds": [0.02, 0.2],
    "late_phones_share": 0.5,
    "late_phones": [1, 3],
    "late_by_clip_share": [0.05, 0.5],
    "gap_share": 0.3,
    "gap_seconds": [0.5, 3.0],
}

SMALL_TABLE = "Small table"
SMALL_TABLE_SEED = 20261216
# A Fitting clip set's draws are its Test clip set's moved this far, as the English sets' were.
FITTING_SEED_MOVED = 1000
# As many as scripts/bench remake hears of each situation, and as the Fitting clip set holds of each.
SMALL_TABLE_CLIPS = 15
# AMI's English Source meetings the Fitting clip set is made from, sharing no person with the Test meetings (40
# people, 2 of them women), as the English Fitting clips were made (git a2d420c6~1, clip_set/scenarios.py).
FITTING_MEETINGS = (
    "TS3004b", "TS3005b", "TS3006b", "TS3007b", "TS3008b", "TS3009b", "TS3010b", "TS3011b", "TS3012b", "IB4003",
)  # fmt: skip
AMI = "ami"
AMI_ANNOTATIONS = "ami_public_manual_1.6.2.zip"
AMI_NITE = "{http://nite.sourceforge.net/}"
# Each unmeasured, a starting value (spec #944), as SMALL_TABLE_PEOPLE is: the main speaker's share of the talk, the
# Phones (each in the room, so each hears the main speaker), and the pauses within one person's turns and between two.
MAIN_SHARE = (0.6, 0.85)
SMALL_TABLE_PHONES = (2, 6)
OWN_PAUSE_SECONDS = (0.2, 1.2)
BETWEEN_PEOPLE_SECONDS = (-0.5, 1.0)
# Taken from the Typical table, as spec #944 asks: the room, its echo, its noise and the talkers' levels, the Phones'
# own settings and how they join, all as RECIPE holds them, itself as the English Typical table was made.
FROM_THE_TYPICAL_TABLE = (
    "clip_seconds",
    "room_metres",
    "reverberation_seconds",
    "talker_level_db",
    "room_noise_db",
    "phone_sensitivity_db",
    "phone_hiss_dbfs",
    "phone_offset_seconds",
    "phone_drift_ppm",
    "timing_check_round_trip_seconds",
    "late_phones_share",
    "late_phones",
    "late_by_clip_share",
    "gap_share",
    "gap_seconds",
)


def small_table_recipe(source: str, fitting: bool) -> dict[str, Any]:
    """A Small table's recipe as each of its clips keeps it, every number marked measured or not."""
    return {
        "scenario": SMALL_TABLE,
        "seed": SMALL_TABLE_SEED + FITTING_SEED_MOVED * fitting,
        "clips": SMALL_TABLE_CLIPS,
        "source": source,
        "people": list(SMALL_TABLE_PEOPLE),
        "main_share": list(MAIN_SHARE),
        "phones": list(SMALL_TABLE_PHONES),
        "own_pause_seconds": list(OWN_PAUSE_SECONDS),
        "between_people_seconds": list(BETWEEN_PEOPLE_SECONDS),
        **{name: RECIPE[name] for name in FROM_THE_TYPICAL_TABLE},
        # None of them measured: the Small table's own are starting values, the rest the Typical table's, themselves
        # unmeasured starting values judged by listening.
        "measured": [],
        "unmeasured": ["people", "main_share", "phones", "own_pause_seconds", "between_people_seconds"],
        "from_the_typical_table": list(FROM_THE_TYPICAL_TABLE),
    }


# The forced aligner, free for commercial use: Omnilingual CTC 300M, code and weights Apache 2.0 (Meta's README, the
# model card), with torchaudio's forced_align, BSD 2-clause; torchaudio's MMS_FA weights are CC BY-NC, so not used.
ALIGNER = "hf-audio/omniasr-ctc-300m-v2"
ALIGNER_REVISION = "fb9c4942543c9f3dbfa09df7d448618dd47cd1b5"
WORD_GAP = " "

# The room and the Phones, as the English Test clips were composed (git a2d420c6~1, clip_set/composing.py).
TALKING_LEVEL = 0.05
FADE_SECONDS = 0.01
HEAD_HEIGHT = 1.2
TABLE_HEIGHT = 0.75
SEAT_DISTANCE = 0.35
TABLE_HALF_WIDTH = 0.5
TABLE_HALF_LENGTH_A_PAIR = 0.3
TABLE_HALF_LENGTH_LEAST = 0.8
SEAT_STRAY = 0.1
PHONE_FROM_THE_EDGE = 0.1
PHONE_MIC_HEIGHT = 0.01
OUT_FROM_A_WALL = 0.3
BY_A_WALL_HEIGHT = (0.3, 2.2)
EITHER_WALL_SHARE = 0.5
MAINS_HERTZ = (50.0, 60.0)
HUM_HARMONICS = (1, 2, 3)
MAINS_SHARE = 0.3
RUMBLE_KEEPS = 0.02
RUMBLE_HOLDS = 0.98
LOUDEST = 0.5
TAPS_IN_WITHIN_SECONDS = 1.0

type Spot = list[float]


@dataclass(frozen=True)
class Stretch:
    """Whole turns of one speaker in a Source meeting, in seconds of it: at a Typical table the first of one speaker's
    unbroken run in a debate. `track` names the audio they are heard in: the debate's one track, or an AMI person's
    headset."""

    person: str
    debate: str
    turns: tuple[Turn, ...]
    track: str = field(default="", compare=False)

    @property
    def heard_in(self) -> str:
        return self.track or self.debate

    @property
    def start_s(self) -> float:
        return self.turns[0].start_s

    @property
    def end_s(self) -> float:
        return self.turns[-1].end_s


@dataclass(frozen=True)
class Placed:
    stretch: Stretch
    at_s: float

    @property
    def end_s(self) -> float:
        return self.at_s + self.stretch.end_s - self.stretch.start_s


class Aligner:
    """Times each word of a turn in its audio."""

    def __init__(self) -> None:
        self._model: Any = AutoModelForCTC.from_pretrained(ALIGNER, revision=ALIGNER_REVISION).eval()
        self._processor: Any = AutoProcessor.from_pretrained(ALIGNER, revision=ALIGNER_REVISION)  # type: ignore[no-untyped-call]
        self._vocab: dict[str, int] = self._processor.tokenizer.get_vocab()

    def timed(self, turn: Turn, debate: np.ndarray) -> Turn:
        """`turn` with each word timed where the aligner hears it; a word with no letter it knows takes the time
        before it. Left spread evenly when its audio is too short to hold its letters."""
        speech = debate[round(turn.start_s * SOURCE_RATE) : round(turn.end_s * SOURCE_RATE)].astype(np.float32) / 32768
        tokens, owners = [], []
        for place, word in enumerate(turn.words):
            if place:
                tokens.append(self._vocab[WORD_GAP])
                owners.append(-1)
            for letter in word.text:
                token = self._vocab.get(letter, self._vocab.get(letter.lower()))
                if token is not None:
                    tokens.append(token)
                    owners.append(place)
        heard = self._processor(speech, sampling_rate=SOURCE_RATE, return_tensors="pt")
        with torch.inference_mode():
            scores = self._model(**heard).logits.log_softmax(-1)
        repeats = sum(one == other for one, other in zip(tokens, tokens[1:], strict=False))
        if not tokens or scores.shape[1] < len(tokens) + repeats:
            return turn
        path, chances = torchaudio.functional.forced_align(
            scores, torch.tensor([tokens]), blank=self._model.config.blank_token_id
        )
        frame = (turn.end_s - turn.start_s) / scores.shape[1]
        spans: dict[int, tuple[int, int]] = {}
        for span, owner in zip(torchaudio.functional.merge_tokens(path[0], chances[0].exp()), owners, strict=True):
            if owner >= 0:
                first, last = spans.get(owner, (span.start, span.end))
                spans[owner] = (min(first, span.start), max(last, span.end))
        words, before = [], turn.start_s
        for place, word in enumerate(turn.words):
            first, last = spans.get(place, (None, None))
            start = before if first is None else round(turn.start_s + first * frame, 3)
            end = before if last is None else round(turn.start_s + last * frame, 3)
            words.append(Word(word.text, start, end))
            before = end
        return replace(turn, start_s=words[0].start_s, end_s=words[-1].end_s, words=tuple(words))


def main() -> None:
    """Makes what is asked, keeps it, records its fingerprint and prints it."""
    bench_folder = Path(sys.argv[1])
    asked = sys.argv[2:]
    home = read_settings(os.environ, HomeShelfSettings)
    shelf = TigrisHomeShelf(home.tigris_home_bucket, BENCH_FOLDER, home.tigris_home_key_id, home.tigris_home_secret)
    if not asked:
        typical_tables(bench_folder, shelf)
        return
    if asked[:1] != ["small-table"] or len(asked) not in (2, 3) or asked[2:] not in ([], ["fitting"]):
        sys.exit("Give scripts/make-test-clips nothing, or small-table <code> [fitting].")
    try:
        small_tables(bench_folder, shelf, asked[1], fitting=asked[2:] == ["fitting"])
    except Stopped as stopped:
        sys.exit(str(stopped))


def typical_tables(bench_folder: Path, shelf: HomeShelf) -> None:
    """Makes AI Hub 464's Typical tables as a set of their own, keeps it, records its fingerprint and prints it."""
    (kept,) = sorted((bench_folder / SOURCE).glob("*.zip"))
    debates, stretches = read_debates(kept)
    print(f"{len(stretches)} one-person stretches of {STRETCH_SECONDS:.0f} s or more in {len(debates)} debates.")
    rng = np.random.default_rng(SEED)
    left = {stretch: True for stretch in stretches}
    plans = [deal(rng, left) for _ in range(CLIPS)]
    aligner = Aligner()
    timed = {
        placed.stretch: tuple(aligner.timed(turn, debates[placed.stretch.debate]) for turn in placed.stretch.turns)
        for plan in plans
        for placed in plan
    }
    making = bench_folder / "test-clip-sets" / f"making-{os.getpid()}"
    shutil.rmtree(making, ignore_errors=True)
    clips = []
    for number, plan in enumerate(plans, start=1):
        name = f"{SITUATION.lower().replace(' ', '-')}-{number}"
        seed = int(np.random.SeedSequence([SEED, number]).generate_state(1)[0])
        clips.append(compose(name, seed, plan, timed, partial(_debate_speech, debates), making))
        print(f"Composed {name}: {len(plan)} stretches, {len(clips[-1]['answer_key'])} turns.")
    description = json.dumps(
        {"format": FORMAT, "spoken_languages": [SPOKEN], "test_clips": clips}, indent=1, sort_keys=True
    ).encode()
    fingerprint = hashlib.sha256(description).hexdigest()
    keep(shelf, fingerprint, description, clips, making)
    turns = sum(len(clip["answer_key"]) for clip in clips)
    (MATERIAL / SPOKEN / "clips.json").write_text(
        json.dumps(
            {
                "test": fingerprint,
                "test_holds": f"{CLIPS} Test clips of a Typical table, {turns} turns of one-person stretches of AI Hub "
                "464's debates, word times from Omnilingual CTC 300M by forced alignment",
            },
            indent=1,
        )
        + "\n"
    )
    print(
        f"Kept {languages.english_name(SPOKEN)}'s Test clip set {fingerprint} and recorded it in {MATERIAL / SPOKEN / 'clips.json'}."
    )


def read_debates(kept: Path) -> tuple[dict[str, np.ndarray], list[Stretch]]:
    """Each debate's one shared track, by name, and every stretch of it. A turn of nothing but noise, or by a speaker
    AI Hub marks "?", ends a run."""
    debates, stretches = {}, []
    with zipfile.ZipFile(kept) as sample:
        for entry in sorted(sample.namelist()):
            file = PurePosixPath(entry)
            if file.suffix != ".json":
                continue
            wav = next(name for name in sample.namelist() if PurePosixPath(name).name == f"{file.stem}.wav")
            debates[file.stem] = np.asarray(soundfile.read(io.BytesIO(sample.read(wav)), dtype="int16")[0])
            run: list[Turn] = []
            for said in json.loads(sample.read(entry))["utterance"]:
                turn = aihub_turn(said, SPOKEN)
                if turn is None or turn.speaker == "?" or (run and run[0].speaker != turn.speaker):
                    stretches += _stretch(file.stem, run)
                    run = []
                if turn is not None and turn.speaker != "?":
                    run.append(turn)
            stretches += _stretch(file.stem, run)
    return debates, stretches


def _stretch(debate: str, run: list[Turn]) -> list[Stretch]:
    for count in range(1, len(run) + 1):
        if run[count - 1].end_s - run[0].start_s >= STRETCH_SECONDS:
            return [Stretch(f"{debate}-{run[0].speaker}", debate, tuple(run[:count]))]
    return []


def deal(rng: np.random.Generator, left: dict[Stretch, bool]) -> list[Placed]:
    """One clip's stretches, each used once in the set: 3 or 4 people's, no one twice in a row, end to end with a
    short pause or a little talk over, while they fit."""
    people = sorted({stretch.person for stretch, unused in left.items() if unused})
    seated = [people[index] for index in rng.choice(len(people), int(rng.integers(PEOPLE[0], PEOPLE[1] + 1)), False)]
    placed: list[Placed] = []
    at = FIRST_AT_SECONDS
    while True:
        room = CLIP_SECONDS - at
        fitting = [
            stretch
            for stretch, unused in left.items()
            if unused
            and stretch.person in seated
            and (not placed or stretch.person != placed[-1].stretch.person)
            and stretch.end_s - stretch.start_s <= room
        ]
        if not fitting:
            return placed
        chosen = fitting[int(rng.integers(len(fitting)))]
        left[chosen] = False
        placed.append(Placed(chosen, at))
        at = placed[-1].end_s + float(rng.uniform(*BETWEEN_STRETCHES_SECONDS))


def compose(
    name: str,
    seed: int,
    plan: list[Placed],
    timed: dict[Stretch, tuple[Turn, ...]],
    speech: Callable[[Stretch], np.ndarray],
    making: Path,
    recipe: dict[str, Any] = RECIPE,
    spoken: str = SPOKEN,
) -> dict[str, Any]:
    """One Test clip of `recipe`, said in `spoken`, as the set keeps it, its Phones' audio written to `making`; each
    stretch's speech, as `speech` gives it, between -1 and 1."""
    rng = np.random.default_rng(seed)
    people = sorted({placed.stretch.person for placed in plan})
    # The last placed, or one it talks over that ends later.
    clip_seconds = max(placed.end_s for placed in plan) + LAST_HEARD_FOR_SECONDS
    samples = round(clip_seconds * SOURCE_RATE)
    room_size = [float(rng.uniform(*side)) for side in recipe["room_metres"]]
    reverberation = float(rng.uniform(*recipe["reverberation_seconds"]))
    absorption, reflections = pra.inverse_sabine(reverberation, room_size)
    room = pra.ShoeBox(room_size, fs=SOURCE_RATE, materials=pra.Material(absorption), max_order=reflections)
    phone_spots = _on_the_table(
        rng, room_size, len(people), int(rng.integers(recipe["phones"][0], recipe["phones"][1] + 1))
    )
    seats = _seats(rng, room_size, len(people))
    levels_db = [float(rng.uniform(*recipe["talker_level_db"])) for _ in people]
    for seat, person in enumerate(people):
        mine = [placed for placed in plan if placed.stretch.person == person]
        room.add_source(seats[seat], signal=_track(samples, mine, speech, TALKING_LEVEL * _gain(levels_db[seat])))
    hum_spot, hum = _room_hum(rng, room_size, samples, recipe)
    room.add_source(hum_spot, signal=hum)
    room.add_microphone_array(np.array(phone_spots).T)
    room.simulate()
    heard: np.ndarray = resample_poly(room.mic_array.signals[:, :samples], PHONE_RATE // SOURCE_RATE, 1, axis=1)
    heard *= np.array([_gain(db) for db in rng.uniform(*recipe["phone_sensitivity_db"], size=len(heard))])[:, None]
    heard *= LOUDEST / float(np.abs(heard).max())
    phones = []
    for number, (audio, simulated) in enumerate(_phones(rng, heard, clip_seconds, recipe), start=1):
        file = f"{name}/phone-{number}.flac"
        flac = io.BytesIO()
        soundfile.write(flac, audio, PHONE_RATE, format="FLAC", subtype="PCM_16")
        (making / name).mkdir(parents=True, exist_ok=True)
        (making / file).write_bytes(flac.getvalue())
        phones.append(
            {
                "name": f"phone-{number}",
                "file": file,
                "sha256": hashlib.sha256(flac.getvalue()).hexdigest(),
                "taps_at_own_clock": simulated.taps_at_own_clock,
                "clock_offset": simulated.clock_offset,
                "drift_ppm": simulated.drift_ppm,
                "missing": [list(span) for span in simulated.missing],
                "round_trips": list(simulated.round_trips),
                "seed": simulated.seed,
            }
        )
    answer_key = list(
        (
            {
                "speaker": placed.stretch.person,
                "start_s": round(placed.at_s + turn.start_s - placed.stretch.start_s, 3),
                "end_s": round(placed.at_s + turn.end_s - placed.stretch.start_s, 3),
                "words": [
                    {
                        "text": word.text,
                        "start_s": round(placed.at_s + word.start_s - placed.stretch.start_s, 3),
                        "end_s": round(placed.at_s + word.end_s - placed.stretch.start_s, 3),
                    }
                    for word in turn.words
                ],
            }
            for placed, turn in sorted(
                ((placed, turn) for placed in plan for turn in timed[placed.stretch]),
                key=lambda said: said[0].at_s + said[1].start_s - said[0].stretch.start_s,
            )
        ),
    )
    layout = {
        "room_metres": [round(side, 3) for side in room_size],
        "reverberation_seconds": round(reverberation, 3),
        "people": [
            {
                "person": person,
                "meeting": next(placed.stretch.debate for placed in plan if placed.stretch.person == person),
                "language": spoken,
                "seat": [round(x, 3) for x in seats[seat]],
                "nearest_phone_metres": round(min(_distance(seats[seat], spot) for spot in phone_spots), 3),
                "level_db": round(levels_db[seat], 2),
                "says_a_line_or_two": False,
            }
            for seat, person in enumerate(people)
        ],
        "phones": [[round(x, 3) for x in spot] for spot in phone_spots],
        "hum": [round(x, 3) for x in hum_spot],
        "other_tables": [],
        "turns": [
            {
                "person": placed.stretch.person,
                "from_s": placed.stretch.start_s,
                "to_s": placed.stretch.end_s,
                "at_s": round(placed.at_s, 3),
            }
            for placed in plan
        ],
    }
    return {
        "name": name,
        "scenario": recipe["scenario"],
        "recipe": recipe,
        "seed": seed,
        "phones": phones,
        "answer_key": answer_key,
        "layout": layout,
    }


def small_tables(bench_folder: Path, shelf: HomeShelf, spoken: str, fitting: bool) -> None:
    """Makes `spoken`'s Small tables, keeps them in its Test, or `fitting` Fitting, clip set in place of any it held,
    and records the set. Raises Stopped, in one line, for a language it can't make them of."""
    material = BenchMaterial(MATERIAL)
    source = material.test_meetings(spoken).source if (MATERIAL / spoken / "meetings.json").exists() else ""
    kind = "fitting" if fitting else "test"
    if source == AMI:
        meetings = FITTING_MEETINGS if fitting else material.test_meetings(spoken).names
        theirs, speech = read_ami(bench_folder / "sources" / AMI, meetings, spoken)
        timed_by: Callable[[Stretch], tuple[Turn, ...]] = _as_timed
    elif source == COLLECTION and not fitting:
        (kept,) = sorted((bench_folder / SOURCE).glob("*.zip"))
        debates, theirs = read_debate_turns(kept, spoken)
        speech = partial(_debate_speech, debates)
        timed_by = partial(_aligned, Aligner(), debates)
    elif source == COLLECTION:
        raise Stopped(
            f"{languages.english_name(spoken)} has no Fitting meetings apart from its Test meetings' debates, so no "
            "Fitting Small tables were made."
        )
    else:
        raise Stopped(f"{languages.english_name(spoken)} has no Source meetings Small tables can be made of.")
    base = material.fitting_clip_set(spoken) if fitting else material.test_clip_set(spoken)
    if base is None:
        raise Stopped(f"{languages.english_name(spoken)} has no {kind.title()} clip set to join Small tables to.")
    recipe = small_table_recipe(source, fitting)
    rng = np.random.default_rng(recipe["seed"])
    plans = [deal_small_table(rng, theirs) for _ in range(SMALL_TABLE_CLIPS)]
    making = bench_folder / "test-clip-sets" / f"making-{os.getpid()}"
    shutil.rmtree(making, ignore_errors=True)
    clips = []
    for number, (plan, main) in enumerate(plans, start=1):
        name = f"{SMALL_TABLE.lower().replace(' ', '-')}-{number}"
        seed = int(np.random.SeedSequence([recipe["seed"], number]).generate_state(1)[0])
        timed = {placed.stretch: timed_by(placed.stretch) for placed in plan}
        clip = compose(name, seed, plan, timed, speech, making, recipe, spoken)
        clip["layout"]["main_speaker"] = main
        clip["layout"]["main_share"] = round(_share_of(main, clip["answer_key"]), 3)
        clips.append(clip)
        print(
            f"Composed {name}: {len(clip['layout']['people'])} people, {len(clip['phones'])} Phones, "
            f"{len(clip['answer_key'])} turns, the main speaker saying {clip['layout']['main_share']:.0%} of it."
        )
    copy = bench_folder / "test-clip-sets"
    described = json.loads(_fetched(shelf, base, DESCRIPTION, copy))
    kept_clips = [clip for clip in described["test_clips"] if clip["scenario"] != SMALL_TABLE]
    description = json.dumps({**described, "test_clips": kept_clips + clips}, indent=1, sort_keys=True).encode()
    fingerprint = hashlib.sha256(description).hexdigest()
    for clip in kept_clips:
        for phone in clip["phones"]:
            shelf.copy(f"{SETS}{base}/{phone['file']}", f"{SETS}{fingerprint}/{phone['file']}")
            # This Mac's copy, where it has one, is shared, not copied.
            had, to = copy / base / phone["file"], making / phone["file"]
            if had.exists():
                to.parent.mkdir(parents=True, exist_ok=True)
                os.link(had, to)
    keep(shelf, fingerprint, description, clips, making)
    situations = _counted(clip["scenario"] for clip in kept_clips + clips)
    kept_material = json.loads((MATERIAL / spoken / "clips.json").read_text())
    kept_material[kind] = fingerprint
    kept_material[f"{kind}_holds"] = (
        f"{len(kept_clips) + len(clips)} {'Fitting' if fitting else 'Test'} clips by situation: "
        + ", ".join(f"{situation} {count}" for situation, count in situations.items())
        + (", which the learned scorers are fitted on and nothing picks from" if fitting else "")
    )
    (MATERIAL / spoken / "clips.json").write_text(json.dumps(kept_material, indent=1) + "\n")
    print(
        f"Kept {languages.english_name(spoken)}'s {kind.title()} clip set {fingerprint}, its {len(clips)} Small tables "
        f"in place of any it held, and recorded it in {MATERIAL / spoken / 'clips.json'}."
    )


def _as_timed(stretch: Stretch) -> tuple[Turn, ...]:
    """`stretch`'s turns, as its Source meeting times them word by word."""
    return stretch.turns


def _aligned(aligner: Aligner, debates: dict[str, np.ndarray], stretch: Stretch) -> tuple[Turn, ...]:
    """`stretch`'s turns, each word timed where the aligner hears it in its debate."""
    return tuple(aligner.timed(turn, debates[stretch.debate]) for turn in stretch.turns)


def _counted(situations: Any) -> dict[str, int]:
    """How many of each situation, in the order first met."""
    counted: dict[str, int] = {}
    for situation in situations:
        counted[situation] = counted.get(situation, 0) + 1
    return counted


def _fetched(shelf: HomeShelf, fingerprint: str, file: str, copy: Path) -> bytes:
    """`file` of the set `fingerprint`, from this Mac's copy, else from the Home shelf."""
    kept = copy / fingerprint / file
    return kept.read_bytes() if kept.exists() else shelf.get(f"{SETS}{fingerprint}/{file}").content


def _share_of(person: str, answer_key: list[dict[str, Any]]) -> float:
    """The share of the Answer key's talk, in seconds, `person` says."""
    seconds: dict[str, float] = {}
    for turn in answer_key:
        seconds[turn["speaker"]] = seconds.get(turn["speaker"], 0.0) + turn["end_s"] - turn["start_s"]
    return seconds.get(person, 0.0) / (sum(seconds.values()) or 1.0)


def read_ami(folder: Path, meetings: tuple[str, ...], spoken: str) -> tuple[dict[str, list[Stretch]], Any]:
    """Each person of AMI's `meetings`, by AMI's name, with their turns in order, each a stretch heard in their headset,
    and how to read a stretch's speech; a turn with an untimed word is left out, as in git a2d420c6~1."""
    theirs: dict[str, list[Stretch]] = {}
    with zipfile.ZipFile(folder / AMI_ANNOTATIONS) as annotations:
        listed = ElementTree.fromstring(annotations.read("corpusResources/meetings.xml"))
        for meeting in listed.iter("meeting"):
            name = meeting.get("observation", "")
            if name not in meetings:
                continue
            for speaker in meeting.iter("speaker"):
                person = speaker.get("global_name", "")
                track = f"{name}.Headset-{speaker.get('channel')}"
                turns = _ami_turns(annotations, f"{name}.{speaker.get('nxt_agent')}", person, spoken)
                theirs.setdefault(person, []).extend(Stretch(person, name, (turn,), track) for turn in turns)

    def speech(stretch: Stretch) -> np.ndarray:
        samples, _ = soundfile.read(
            folder / "audio" / f"{stretch.track}.wav",
            start=round(stretch.start_s * SOURCE_RATE),
            stop=round(stretch.end_s * SOURCE_RATE),
            dtype="float64",
        )
        return np.asarray(samples)

    return theirs, speech


def _ami_turns(annotations: zipfile.ZipFile, speaker: str, person: str, spoken: str) -> list[Turn]:
    words: dict[str, Word | None] = {}
    order: list[str] = []
    for element in ElementTree.fromstring(annotations.read(f"words/{speaker}.words.xml")):
        element_id = element.get(f"{AMI_NITE}id", "")
        order.append(element_id)
        start, end = element.get("starttime"), element.get("endtime")
        if element.tag == "w" and element.get("punc") != "true":
            words[element_id] = Word(element.text or "", float(start), float(end)) if start and end else None
    turns = []
    for segment in ElementTree.fromstring(annotations.read(f"segments/{speaker}.segments.xml")).iter("segment"):
        child = segment.find(f"{AMI_NITE}child")
        reached = re.findall(r"id\(([^)]+)\)", child.get("href", "") if child is not None else "")
        if not reached:
            continue
        said = [words[one] for one in order[order.index(reached[0]) : order.index(reached[-1]) + 1] if one in words]
        timed = [word for word in said if word is not None]
        if timed and len(timed) == len(said):
            turns.append(Turn(person, timed[0].start_s, timed[-1].end_s, tuple(timed), spoken))
    return sorted(turns, key=lambda turn: turn.start_s)


def read_debate_turns(kept: Path, spoken: str) -> tuple[dict[str, np.ndarray], dict[str, list[Stretch]]]:
    """Each debate's one shared track, by name, and every speaker of every debate with each of their turns, in the
    order said, as a stretch of its own. Noise, and a speaker AI Hub marks "?", are left out."""
    debates: dict[str, np.ndarray] = {}
    theirs: dict[str, list[Stretch]] = {}
    with zipfile.ZipFile(kept) as sample:
        for entry in sorted(sample.namelist()):
            file = PurePosixPath(entry)
            if file.suffix != ".json":
                continue
            wav = next(name for name in sample.namelist() if PurePosixPath(name).name == f"{file.stem}.wav")
            debates[file.stem] = np.asarray(soundfile.read(io.BytesIO(sample.read(wav)), dtype="int16")[0])
            for said in json.loads(sample.read(entry))["utterance"]:
                turn = aihub_turn(said, spoken)
                if turn is not None and turn.speaker != "?":
                    person = f"{file.stem}-{turn.speaker}"
                    theirs.setdefault(person, []).append(Stretch(person, file.stem, (turn,)))
    return debates, theirs


def deal_small_table(rng: np.random.Generator, theirs: dict[str, list[Stretch]]) -> tuple[list[Placed], str]:
    """One Small table's turns, each used once in the set, and its main speaker, among 1 to 3 others, who talks next
    while saying under the share drawn; it ends when their next turn no longer fits."""
    # Each person's turns follow on as they said them, from a point drawn at random; another's turn longer than their
    # even part of the talk the main speaker leaves is passed over, so the main speaker keeps most of it.
    seconds = {person: sum(one.end_s - one.start_s for one in turns) for person, turns in theirs.items()}
    mains = sorted(person for person in theirs if seconds[person] >= MAIN_SHARE[1] * CLIP_SECONDS)
    main = mains[int(rng.integers(len(mains)))]
    others_left = sorted(person for person in theirs if person != main and theirs[person])
    count = int(rng.integers(SMALL_TABLE_PEOPLE[0], SMALL_TABLE_PEOPLE[1] + 1)) - 1
    others = [others_left[index] for index in rng.choice(len(others_left), count, replace=False)]
    share = float(rng.uniform(*MAIN_SHARE))
    # Where each person's turns are taken from next.
    at_turn = {person: int(rng.integers(len(theirs[person]))) for person in [main, *others]}
    # The main speaker starts at the beginning of a long enough run of their turns.
    at_turn[main] = int(rng.integers(max(1, len(theirs[main]) // 2)))
    said = {person: 0.0 for person in [main, *others]}
    ends = {person: 0.0 for person in [main, *others]}
    placed: list[Placed] = []
    at = FIRST_AT_SECONDS
    talking = [main, *others]
    while main in talking:
        total = sum(said.values())
        others_talking = [person for person in talking if person != main]
        if main in talking and (not others_talking or said[main] <= share * total):
            person = main
        else:
            person = others_talking[int(rng.integers(len(others_talking)))]
        mine = theirs[person]
        if at_turn[person] >= len(mine):
            talking.remove(person)
            continue
        stretch = mine[at_turn[person]]
        seconds_said = stretch.end_s - stretch.start_s
        # Another's turn longer than their even part of the talk the main speaker leaves is passed over.
        if person != main and seconds_said > (1 - share) * CLIP_SECONDS / len(others):
            at_turn[person] += 1
            continue
        if placed:
            pause = OWN_PAUSE_SECONDS if placed[-1].stretch.person == person else BETWEEN_PEOPLE_SECONDS
            at = placed[-1].end_s + float(rng.uniform(*pause))
        # Nobody talks over themselves.
        at = max(at, ends[person] + OWN_PAUSE_SECONDS[0]) if ends[person] else at
        if at + seconds_said > CLIP_SECONDS:
            talking.remove(person)
            continue
        at_turn[person] += 1
        placed.append(Placed(stretch, at))
        said[person] += seconds_said
        ends[person] = placed[-1].end_s
    used = {placed_one.stretch for placed_one in placed}
    for person in [main, *others]:
        theirs[person] = [one for one in theirs[person] if one not in used]
    return placed, main


def keep(shelf: HomeShelf, fingerprint: str, description: bytes, clips: list[dict[str, Any]], making: Path) -> None:
    """On the Home shelf, its description last, so a set whose description is kept is whole; and on this Mac."""
    for clip in clips:
        for phone in clip["phones"]:
            shelf.put(f"{SETS}{fingerprint}/{phone['file']}", (making / phone["file"]).read_bytes())
    shelf.put(f"{SETS}{fingerprint}/{DESCRIPTION}", description)
    (making / DESCRIPTION).write_bytes(description)
    shutil.rmtree(making.parent / fingerprint, ignore_errors=True)
    making.rename(making.parent / fingerprint)


def _debate_speech(debates: dict[str, np.ndarray], stretch: Stretch) -> np.ndarray:
    """`stretch` as its debate's one track holds it, between -1 and 1."""
    debate = debates[stretch.heard_in]
    speech: np.ndarray = debate[round(stretch.start_s * SOURCE_RATE) : round(stretch.end_s * SOURCE_RATE)] / 32768
    return speech


def _track(samples: int, placed: list[Placed], speech_of: Callable[[Stretch], np.ndarray], level: float) -> np.ndarray:
    track = np.zeros(samples)
    fade = round(FADE_SECONDS * SOURCE_RATE)
    talking = np.zeros(samples, dtype=bool)
    for one in placed:
        speech = speech_of(one.stretch)
        ramp = np.minimum(1.0, np.minimum(np.arange(len(speech)) + 1, np.arange(len(speech))[::-1] + 1) / fade)
        begin = round(one.at_s * SOURCE_RATE)
        speech = speech[: samples - begin]
        track[begin : begin + len(speech)] += speech * ramp[: len(speech)]
        talking[begin : begin + len(speech)] = True
    loudness = float(np.sqrt(np.mean(track[talking] ** 2))) if talking.any() else 0.0
    return track * (level / loudness) if loudness else track


def _table(room_size: list[float], people: int) -> tuple[float, float, float, float]:
    half_length = max(TABLE_HALF_LENGTH_LEAST, TABLE_HALF_LENGTH_A_PAIR * np.ceil(people / 2))
    return room_size[0] / 2, room_size[1] / 2, half_length, TABLE_HALF_WIDTH


def _seats(rng: np.random.Generator, room_size: list[float], people: int) -> list[Spot]:
    x, y, half_length, half_width = _table(room_size, people)
    out_length, out_width = half_length + SEAT_DISTANCE, half_width + SEAT_DISTANCE
    perimeter = 4 * (out_length + out_width)
    start = rng.uniform(0, perimeter)
    heads: dict[int, Spot] = {}
    for place, seat in enumerate(rng.permutation(people)):
        along = (start + place * perimeter / people + rng.uniform(-SEAT_STRAY, SEAT_STRAY)) % perimeter
        for side_x, side_y, length in (
            ((-1, 1), (-1, -1), 2 * out_length),
            ((1, 1), (-1, 1), 2 * out_width),
            ((1, -1), (1, 1), 2 * out_length),
            ((-1, -1), (1, -1), 2 * out_width),
        ):
            if along <= length:
                share = along / length
                heads[int(seat)] = [
                    x + out_length * (side_x[0] + (side_x[1] - side_x[0]) * share),
                    y + out_width * (side_y[0] + (side_y[1] - side_y[0]) * share),
                    HEAD_HEIGHT,
                ]
                break
            along -= length
    return [heads[seat] for seat in range(people)]


def _on_the_table(rng: np.random.Generator, room_size: list[float], people: int, phones: int) -> list[Spot]:
    x, y, half_length, half_width = _table(room_size, people)
    return [
        [
            x + rng.uniform(-1, 1) * (half_length - PHONE_FROM_THE_EDGE),
            y + rng.uniform(-1, 1) * (half_width - PHONE_FROM_THE_EDGE),
            TABLE_HEIGHT + PHONE_MIC_HEIGHT,
        ]
        for _ in range(phones)
    ]


def _room_hum(
    rng: np.random.Generator, room_size: list[float], samples: int, recipe: dict[str, Any]
) -> tuple[Spot, np.ndarray]:
    spot = [
        rng.uniform(OUT_FROM_A_WALL, room_size[0] - OUT_FROM_A_WALL),
        rng.uniform(OUT_FROM_A_WALL, room_size[1] - OUT_FROM_A_WALL),
        rng.uniform(*BY_A_WALL_HEIGHT),
    ]
    wall = int(rng.integers(2))
    spot[wall] = OUT_FROM_A_WALL if rng.random() < EITHER_WALL_SHARE else room_size[wall] - OUT_FROM_A_WALL
    level = TALKING_LEVEL * _gain(rng.uniform(*recipe["room_noise_db"]))
    time = np.arange(samples) / SOURCE_RATE
    mains = float(rng.choice(MAINS_HERTZ))
    hum = sum(
        np.sin(2 * np.pi * mains * harmonic * time + rng.uniform(0, 2 * np.pi)) / harmonic for harmonic in HUM_HARMONICS
    )
    rumble = lfilter([RUMBLE_KEEPS], [1, -RUMBLE_HOLDS], rng.normal(size=samples))
    sound = np.asarray(hum) * MAINS_SHARE + rumble / float(np.std(rumble))
    return spot, sound * (level / float(np.sqrt(np.mean(sound**2))))


def _phones(
    rng: np.random.Generator, heard: np.ndarray, clip_seconds: float, recipe: dict[str, Any]
) -> list[tuple[np.ndarray, SimulatedPhone]]:
    """The first is the reference: on the clip's own clock, from its start."""
    count = len(heard)
    joins = np.concatenate([[0.0], rng.uniform(0, TAPS_IN_WITHIN_SECONDS, count - 1)])
    if rng.random() < recipe["late_phones_share"]:
        late = min(int(rng.integers(recipe["late_phones"][0], recipe["late_phones"][1] + 1)), count - 1)
        for phone in rng.choice(np.arange(1, count), size=late, replace=False):
            joins[phone] = rng.uniform(*recipe["late_by_clip_share"]) * clip_seconds
    offsets = np.concatenate(
        [[0.0], rng.uniform(recipe["phone_offset_seconds"][0], recipe["phone_offset_seconds"][1], count - 1)]
    )
    drifts = np.concatenate([[0.0], rng.uniform(recipe["phone_drift_ppm"][0], recipe["phone_drift_ppm"][1], count - 1)])
    gapped = int(rng.integers(count)) if rng.random() < recipe["gap_share"] else -1
    clip_time = np.arange(heard.shape[1]) / PHONE_RATE
    phones = []
    for phone in range(count):
        offset, drift = round(float(offsets[phone]), 6), round(float(drifts[phone]), 3)
        # It taps when the clip reaches its join, whatever its own clock reads then.
        untapped = SimulatedPhone(_silent, PHONE_RATE, clock_offset=offset, drift_ppm=drift)
        on_its_clock = replace(untapped, taps_at_own_clock=round(float(untapped.clock(joins[phone])), 6))
        sent = int(on_its_clock.heard_at(np.array([clip_seconds]))[0])
        audio = np.interp(on_its_clock.moments_of(np.arange(sent)), clip_time, heard[phone])
        audio += rng.normal(0, _gain(rng.uniform(*recipe["phone_hiss_dbfs"])), sent)
        missing: tuple[tuple[float, float], ...] = ()
        if phone == gapped:
            length = rng.uniform(*recipe["gap_seconds"])
            begin = rng.uniform(0, max(0.0, sent / PHONE_RATE - length))
            missing = ((round(begin, 3), round(begin + length, 3)),)
            audio[round(missing[0][0] * PHONE_RATE) : round(missing[0][1] * PHONE_RATE)] = 0
        recorded = np.clip(np.round(audio * 32767), -32768, 32767).astype(np.int16)
        phones.append((recorded, replace(on_its_clock, hears=partial(_recorded, recorded), missing=missing)))
    # Each Phone's seed for its timing checks' draws, drawn after everything else, so it moves no sound.
    seeds = rng.integers(2**32, size=count)
    round_trips = (recipe["timing_check_round_trip_seconds"][0], recipe["timing_check_round_trip_seconds"][1])
    return [
        (audio, replace(simulated, round_trips=round_trips, seed=int(seeds[phone])))
        for phone, (audio, simulated) in enumerate(phones)
    ]


def _silent(first: int, moments: np.ndarray) -> np.ndarray:
    return np.zeros(0, dtype=np.int16)


def _recorded(audio: np.ndarray, first: int, moments: np.ndarray) -> np.ndarray:
    return audio[first : first + len(moments)]


def _distance(one: Spot, other: Spot) -> float:
    return float(np.linalg.norm(np.subtract(one, other)))


def _gain(db: float) -> float:
    return float(10 ** (db / 20))


if __name__ == "__main__":
    main()
