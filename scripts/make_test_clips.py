"""Makes a Test clip set from AI Hub 464's four TV debates on the Mac, in the language its Bench material says they
are said in: one-person stretches, each the first 30 s or more of whole turns of one speaker's unbroken run, placed
into made-up rooms of a Typical table, with word times from a forced aligner. Keeps the set on the Home shelf and
records its fingerprint in that language's material. Run by hand as scripts/make-test-clips; it rents nothing."""

import hashlib
import io
import json
import os
import shutil
import sys
import zipfile
from dataclasses import dataclass, replace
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
from voicewell.bench.remaking import HomeShelfSettings
from voicewell.bench.timed_turns import Turn, Word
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
    """The first whole turns of one speaker's unbroken run in a debate, in seconds of the debate."""

    person: str
    debate: str
    turns: tuple[Turn, ...]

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
    """Makes the set, keeps it, records its fingerprint and prints it."""
    bench_folder = Path(sys.argv[1])
    home = read_settings(os.environ, HomeShelfSettings)
    shelf = TigrisHomeShelf(home.tigris_home_bucket, BENCH_FOLDER, home.tigris_home_key_id, home.tigris_home_secret)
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
        clips.append(compose(name, seed, plan, timed, debates, making))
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
    debates: dict[str, np.ndarray],
    making: Path,
) -> dict[str, Any]:
    """One Test clip as the set keeps it, its Phones' audio written to `making`."""
    rng = np.random.default_rng(seed)
    people = sorted({placed.stretch.person for placed in plan})
    clip_seconds = plan[-1].end_s + LAST_HEARD_FOR_SECONDS
    samples = round(clip_seconds * SOURCE_RATE)
    room_size = [float(rng.uniform(*side)) for side in RECIPE["room_metres"]]
    reverberation = float(rng.uniform(*RECIPE["reverberation_seconds"]))
    absorption, reflections = pra.inverse_sabine(reverberation, room_size)
    room = pra.ShoeBox(room_size, fs=SOURCE_RATE, materials=pra.Material(absorption), max_order=reflections)
    phone_spots = _on_the_table(
        rng, room_size, len(people), int(rng.integers(RECIPE["phones"][0], RECIPE["phones"][1] + 1))
    )
    seats = _seats(rng, room_size, len(people))
    levels_db = [float(rng.uniform(*RECIPE["talker_level_db"])) for _ in people]
    for seat, person in enumerate(people):
        mine = [placed for placed in plan if placed.stretch.person == person]
        room.add_source(seats[seat], signal=_track(samples, mine, debates, TALKING_LEVEL * _gain(levels_db[seat])))
    hum_spot, hum = _room_hum(rng, room_size, samples)
    room.add_source(hum_spot, signal=hum)
    room.add_microphone_array(np.array(phone_spots).T)
    room.simulate()
    heard: np.ndarray = resample_poly(room.mic_array.signals[:, :samples], PHONE_RATE // SOURCE_RATE, 1, axis=1)
    heard *= np.array([_gain(db) for db in rng.uniform(*RECIPE["phone_sensitivity_db"], size=len(heard))])[:, None]
    heard *= LOUDEST / float(np.abs(heard).max())
    phones = []
    for number, (audio, simulated) in enumerate(_phones(rng, heard, clip_seconds), start=1):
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
                "meeting": person.split("-")[0],
                "language": SPOKEN,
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
        "scenario": SITUATION,
        "recipe": RECIPE,
        "seed": seed,
        "phones": phones,
        "answer_key": answer_key,
        "layout": layout,
    }


def keep(shelf: HomeShelf, fingerprint: str, description: bytes, clips: list[dict[str, Any]], making: Path) -> None:
    """On the Home shelf, its description last, so a set whose description is kept is whole; and on this Mac."""
    for clip in clips:
        for phone in clip["phones"]:
            shelf.put(f"{SETS}{fingerprint}/{phone['file']}", (making / phone["file"]).read_bytes())
    shelf.put(f"{SETS}{fingerprint}/{DESCRIPTION}", description)
    (making / DESCRIPTION).write_bytes(description)
    shutil.rmtree(making.parent / fingerprint, ignore_errors=True)
    making.rename(making.parent / fingerprint)


def _track(samples: int, placed: list[Placed], debates: dict[str, np.ndarray], level: float) -> np.ndarray:
    track = np.zeros(samples)
    fade = round(FADE_SECONDS * SOURCE_RATE)
    talking = np.zeros(samples, dtype=bool)
    for one in placed:
        debate = debates[one.stretch.debate]
        speech = debate[round(one.stretch.start_s * SOURCE_RATE) : round(one.stretch.end_s * SOURCE_RATE)] / 32768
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


def _room_hum(rng: np.random.Generator, room_size: list[float], samples: int) -> tuple[Spot, np.ndarray]:
    spot = [
        rng.uniform(OUT_FROM_A_WALL, room_size[0] - OUT_FROM_A_WALL),
        rng.uniform(OUT_FROM_A_WALL, room_size[1] - OUT_FROM_A_WALL),
        rng.uniform(*BY_A_WALL_HEIGHT),
    ]
    wall = int(rng.integers(2))
    spot[wall] = OUT_FROM_A_WALL if rng.random() < EITHER_WALL_SHARE else room_size[wall] - OUT_FROM_A_WALL
    level = TALKING_LEVEL * _gain(rng.uniform(*RECIPE["room_noise_db"]))
    time = np.arange(samples) / SOURCE_RATE
    mains = float(rng.choice(MAINS_HERTZ))
    hum = sum(
        np.sin(2 * np.pi * mains * harmonic * time + rng.uniform(0, 2 * np.pi)) / harmonic for harmonic in HUM_HARMONICS
    )
    rumble = lfilter([RUMBLE_KEEPS], [1, -RUMBLE_HOLDS], rng.normal(size=samples))
    sound = np.asarray(hum) * MAINS_SHARE + rumble / float(np.std(rumble))
    return spot, sound * (level / float(np.sqrt(np.mean(sound**2))))


def _phones(
    rng: np.random.Generator, heard: np.ndarray, clip_seconds: float
) -> list[tuple[np.ndarray, SimulatedPhone]]:
    """The first is the reference: on the clip's own clock, from its start."""
    count = len(heard)
    joins = np.concatenate([[0.0], rng.uniform(0, TAPS_IN_WITHIN_SECONDS, count - 1)])
    if rng.random() < RECIPE["late_phones_share"]:
        late = min(int(rng.integers(RECIPE["late_phones"][0], RECIPE["late_phones"][1] + 1)), count - 1)
        for phone in rng.choice(np.arange(1, count), size=late, replace=False):
            joins[phone] = rng.uniform(*RECIPE["late_by_clip_share"]) * clip_seconds
    offsets = np.concatenate(
        [[0.0], rng.uniform(RECIPE["phone_offset_seconds"][0], RECIPE["phone_offset_seconds"][1], count - 1)]
    )
    drifts = np.concatenate([[0.0], rng.uniform(RECIPE["phone_drift_ppm"][0], RECIPE["phone_drift_ppm"][1], count - 1)])
    gapped = int(rng.integers(count)) if rng.random() < RECIPE["gap_share"] else -1
    clip_time = np.arange(heard.shape[1]) / PHONE_RATE
    phones = []
    for phone in range(count):
        offset, drift = round(float(offsets[phone]), 6), round(float(drifts[phone]), 3)
        # It taps when the clip reaches its join, whatever its own clock reads then.
        untapped = SimulatedPhone(_silent, PHONE_RATE, clock_offset=offset, drift_ppm=drift)
        on_its_clock = replace(untapped, taps_at_own_clock=round(float(untapped.clock(joins[phone])), 6))
        sent = int(on_its_clock.heard_at(np.array([clip_seconds]))[0])
        audio = np.interp(on_its_clock.moments_of(np.arange(sent)), clip_time, heard[phone])
        audio += rng.normal(0, _gain(rng.uniform(*RECIPE["phone_hiss_dbfs"])), sent)
        missing: tuple[tuple[float, float], ...] = ()
        if phone == gapped:
            length = rng.uniform(*RECIPE["gap_seconds"])
            begin = rng.uniform(0, max(0.0, sent / PHONE_RATE - length))
            missing = ((round(begin, 3), round(begin + length, 3)),)
            audio[round(missing[0][0] * PHONE_RATE) : round(missing[0][1] * PHONE_RATE)] = 0
        recorded = np.clip(np.round(audio * 32767), -32768, 32767).astype(np.int16)
        phones.append((recorded, replace(on_its_clock, hears=partial(_recorded, recorded), missing=missing)))
    # Each Phone's seed for its timing checks' draws, drawn after everything else, so it moves no sound.
    seeds = rng.integers(2**32, size=count)
    round_trips = (RECIPE["timing_check_round_trip_seconds"][0], RECIPE["timing_check_round_trip_seconds"][1])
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
