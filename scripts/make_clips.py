"""Makes English's Test set for the 2×2 Diarization benchmark, keeps it on the Home shelf and records it in the
Benchmark's material: 5 one-speaker and 5 two-speaker Clips from English Test meetings, each heard by 2 Phones in the
ordinary simulated room, the room and Phones the Training set was made in too. Run by hand as scripts/make-clips; it
rents nothing."""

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
from pathlib import Path
from typing import Any

import numpy as np
import pyroomacoustics as pra
import soundfile
from scipy.signal import lfilter, resample_poly

from voicewell.benchmark.clips import MATERIAL, PHONE_RATE, Turn, Word
from voicewell.benchmark.stored_outputs import HomeShelfSettings
from voicewell.benchmark.diarization import SOURCE_LANGUAGE
from voicewell.home_shelf import HomeShelf
from voicewell.home_shelf.adapter import BENCHMARK_FOLDER, TigrisHomeShelf
from voicewell.played_table import SimulatedPhone
from voicewell.settings import read_settings

SOURCE_RATE = 16_000
FORMAT = "Test set 5"
SETS = "test-sets/"
DESCRIPTION = "set.json"
LAST_HEARD_FOR_SECONDS = 1.0
# The ordinary simulated room and its Phones' own settings, each a starting value judged by listening, as the English
# Test set's first Clips were made; a Condition adds its own name, seed, people and Phones.
ROOM: dict[str, Any] = {
    "clip_seconds": 120.0,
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
# AMI's English Source meetings the Training set is made from, sharing no person with the Test meetings (40 people, 2 of
# them women), as the English Training set was made (git a2d420c6~1, clip_set/scenarios.py).
TRAINING_MEETINGS = (
    "TS3004b", "TS3005b", "TS3006b", "TS3007b", "TS3008b", "TS3009b", "TS3010b", "TS3011b", "TS3012b", "IB4003",
)  # fmt: skip
AMI = "ami"
SEED = 20261216
# Picked by hand from the English Test meetings where each takes the most Turns, each a different person, 3 of the 5
# alone women: each one-speaker Clip is a Speaker's own Turns, each two-speaker Clip two Speakers of one meeting.
ONE_SPEAKER = (("EN2006a", "FEE087"), ("ES2008a", "FEE032"), ("ES2013b", "FEE051"), ("IS1008b", "MIO086"),
    ("IS1003b", "MIO035"))  # fmt: skip
TWO_SPEAKERS = (("ES2016b", "FEE064", "MEE061"), ("EN2009d", "FEE083", "FEE096"), ("ES2012b", "MEE045", "MEE048"),
    ("IS1001b", "FIO074", "MIO043"), ("EN2002b", "FEO072", "MEE073"))  # fmt: skip
# The longest a silence between Turns is kept, drawn for each: after the same Speaker, and after the other. Guessed as
# natural pauses, the same Speaker's as for the earlier Clips where 2 to 4 Speakers talk (git tag big-tables-archive).
OWN_PAUSE_SECONDS = (0.2, 1.2)
BETWEEN_SPEAKERS_SECONDS = (0.0, 1.0)
FIRST_AT_SECONDS = 0.5
# Picking where a Clip's Turns start, the most Turns win, short replies being where one person splits; each second a
# removed person talks over counts as this many Turns fewer, as their voice is faint in the Speaker's headset. Guessed.
TALKED_OVER_COUNTS = 2.0
AMI_ANNOTATIONS = "ami_public_manual_1.6.2.zip"
AMI_NITE = "{http://nite.sourceforge.net/}"

# The room and the Phones, as the English Test set's Clips were composed (git a2d420c6~1, clip_set/composing.py).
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
    """Whole turns of one Speaker in a Source meeting, in seconds of it, heard in the audio of their `headset`."""

    speaker: str
    meeting: str
    turns: tuple[Turn, ...]
    headset: str = field(compare=False)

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


def read_test_meetings(language: str) -> tuple[str, ...]:
    """The names of `language`'s Test meetings, kept in the Benchmark's material; exits, in one sentence, for none."""
    kept = MATERIAL / language / "meetings.json"
    meetings = tuple(json.loads(kept.read_text()).get("test") or ()) if kept.exists() else ()
    if not meetings:
        sys.exit(f"{language} has no Test meetings yet.")
    return meetings


def main() -> None:
    """Makes the Test set, keeps it, records it in the Benchmark's material and prints what it made."""
    benchmark_folder = Path(sys.argv[1])
    home = read_settings(os.environ, HomeShelfSettings)
    shelf = TigrisHomeShelf(home.tigris_home_bucket, BENCHMARK_FOLDER, home.tigris_home_key_id, home.tigris_home_secret)
    asked = [(meeting, people) for meeting, *people in (*ONE_SPEAKER, *TWO_SPEAKERS)]
    test_meetings = read_test_meetings(SOURCE_LANGUAGE)
    assert all(meeting in test_meetings for meeting, _ in asked), "every Clip comes from an English Test meeting"
    theirs, speech = read_ami(
        benchmark_folder / "sources" / AMI, tuple(meeting for meeting, _ in asked), SOURCE_LANGUAGE
    )
    making = benchmark_folder / SETS / f"making-{os.getpid()}"
    shutil.rmtree(making, ignore_errors=True)
    clips = []
    for number, (meeting, people) in enumerate(asked, start=1):
        speakers = "1 speaker" if len(people) == 1 else "2 speakers"
        recipe = {
            **ROOM,
            # The Condition its Phones all hear it in; heard by phone 1 alone, it is also the 1-phone one.
            "condition": f"{speakers} heard by 2 phones",
            "seed": SEED,
            "source": AMI,
            # Phone 1 hears all along, so heard alone it is a whole 1-phone session.
            "phones": [2, 2],
            "gap_share": 0.0,
            "own_pause_seconds": list(OWN_PAUSE_SECONDS),
            "between_speakers_seconds": list(BETWEEN_SPEAKERS_SECONDS),
        }
        seed = int(np.random.SeedSequence([SEED, number]).generate_state(1)[0])
        plan = in_real_order(np.random.default_rng(seed), theirs, meeting, people, recipe["clip_seconds"])
        name = f"{speakers.replace(' ', '-')}-{number}"
        clip = compose(name, seed, plan, {placed.stretch: placed.stretch.turns for placed in plan}, speech, making,
            recipe, SOURCE_LANGUAGE)  # fmt: skip
        clips.append(clip)
        said = {
            speaker: sum(t["end_s"] - t["start_s"] for t in clip["reference"] if t["speaker"] == speaker)
            for speaker in people
        }
        print(
            f"Composed {name} from {meeting}: {len(clip['reference'])} Turns, "
            + ", ".join(f"{speaker} {seconds:.0f} s" for speaker, seconds in said.items())
            + f", {soundfile.info(making / clip['phones'][0]['file']).duration:.0f} s long."
        )
    description = json.dumps(
        {"format": FORMAT, "spoken_languages": [SOURCE_LANGUAGE], "clips": clips}, indent=1, sort_keys=True
    )
    fingerprint = hashlib.sha256(description.encode()).hexdigest()
    keep(shelf, fingerprint, description.encode(), clips, making)
    clips_file = MATERIAL / SOURCE_LANGUAGE / "clips.json"
    kept_material = json.loads(clips_file.read_text())
    kept_material["test"] = fingerprint
    kept_material["test_holds"] = (
        f"{len(ONE_SPEAKER)} one-speaker and {len(TWO_SPEAKERS)} two-speaker Clips of the Test set, each heard by 2 Phones"
    )
    clips_file.write_text(json.dumps(kept_material, indent=1) + "\n")
    print(f"Kept English's Test set {fingerprint} and recorded it in {clips_file}.")


def in_real_order(
    rng: np.random.Generator, theirs: dict[str, list[Stretch]], meeting: str, people: list[str], clip_seconds: float
) -> list[Placed]:
    """`people`'s Turns in `meeting` in their real order, every other Speaker's left out and each silence shortened to a
    natural pause, as many as fit in `clip_seconds`: from where they take the most Turns that nobody removed talks over."""
    said = sorted(
        (stretch for speaker in people for stretch in theirs[speaker] if stretch.meeting == meeting),
        key=lambda stretch: stretch.start_s,
    )
    removed = [
        stretch for speaker, stretches in theirs.items() if speaker not in people for stretch in stretches
        if stretch.meeting == meeting
    ]  # fmt: skip
    # One draw for each silence before a Turn, so every start shortens a silence alike.
    draws = rng.uniform(size=len(said))

    def worth(plan: list[Placed]) -> float:
        turns = [sum(p.stretch.speaker == speaker for p in plan) for speaker in people]
        over = sum(
            max(0.0, min(p.stretch.end_s, other.end_s) - max(p.stretch.start_s, other.start_s))
            for p in plan
            for other in removed
        )
        return min(turns) - TALKED_OVER_COUNTS * over

    plans = [_laid(said[first:], draws[first:], clip_seconds) for first in range(len(said))]
    return max(plans, key=worth)


def _laid(said: list[Stretch], draws: np.ndarray, clip_seconds: float) -> list[Placed]:
    """`said` laid from the clip's start in order, each silence cut to its drawn pause, while they fit."""
    plan: list[Placed] = []
    cut = 0.0
    for stretch, draw in zip(said, draws, strict=True):
        if plan:
            last = max(plan, key=lambda placed: placed.stretch.end_s).stretch
            # A Speaker's next Turn never starts before their last ends, so nobody talks over themselves.
            if any(p.stretch.speaker == stretch.speaker and p.stretch.end_s > stretch.start_s for p in plan):
                continue
            least, most = OWN_PAUSE_SECONDS if last.speaker == stretch.speaker else BETWEEN_SPEAKERS_SECONDS
            cut += max(0.0, stretch.start_s - last.end_s - (least + draw * (most - least)))
        at = FIRST_AT_SECONDS + stretch.start_s - said[0].start_s - cut
        if at + stretch.end_s - stretch.start_s > clip_seconds:
            break
        plan.append(Placed(stretch, at))
    return plan


def compose(
    name: str,
    seed: int,
    plan: list[Placed],
    timed: dict[Stretch, tuple[Turn, ...]],
    speech: Callable[[Stretch], np.ndarray],
    making: Path,
    recipe: dict[str, Any],
    language: str,
) -> dict[str, Any]:
    """One Clip of `recipe`, said in `language`, as the set keeps it, its Phones' audio written to `making`; each
    stretch's speech, as `speech` gives it, between -1 and 1."""
    rng = np.random.default_rng(seed)
    people = sorted({placed.stretch.speaker for placed in plan})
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
    for seat, speaker in enumerate(people):
        mine = [placed for placed in plan if placed.stretch.speaker == speaker]
        room.add_source(seats[seat], signal=_speaking(samples, mine, speech, TALKING_LEVEL * _gain(levels_db[seat])))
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
    reference = list(
        (
            {
                "speaker": placed.stretch.speaker,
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
                "speaker": speaker,
                "meeting": next(placed.stretch.meeting for placed in plan if placed.stretch.speaker == speaker),
                "language": language,
                "seat": [round(x, 3) for x in seats[seat]],
                "nearest_phone_metres": round(min(_distance(seats[seat], spot) for spot in phone_spots), 3),
                "level_db": round(levels_db[seat], 2),
                "says_a_line_or_two": False,
            }
            for seat, speaker in enumerate(people)
        ],
        "phones": [[round(x, 3) for x in spot] for spot in phone_spots],
        "hum": [round(x, 3) for x in hum_spot],
        "turns": [
            {
                "speaker": placed.stretch.speaker,
                "from_s": placed.stretch.start_s,
                "to_s": placed.stretch.end_s,
                "at_s": round(placed.at_s, 3),
            }
            for placed in plan
        ],
    }
    return {
        "name": name,
        "condition": recipe["condition"],
        "recipe": recipe,
        "seed": seed,
        "phones": phones,
        "reference": reference,
        "layout": layout,
    }


def read_ami(folder: Path, meetings: tuple[str, ...], language: str) -> tuple[dict[str, list[Stretch]], Any]:
    """Each Speaker of the Source meetings `meetings`, by their name there, with their turns in order, each a stretch
    heard in their headset, and how to read a stretch's speech; a turn with an untimed word is left out, as in git a2d420c6~1."""
    theirs: dict[str, list[Stretch]] = {}
    with zipfile.ZipFile(folder / AMI_ANNOTATIONS) as annotations:
        listed = ElementTree.fromstring(annotations.read("corpusResources/meetings.xml"))
        for meeting in listed.iter("meeting"):
            name = meeting.get("observation", "")
            if name not in meetings:
                continue
            for listed_speaker in meeting.iter("speaker"):
                speaker = listed_speaker.get("global_name", "")
                headset = f"{name}.Headset-{listed_speaker.get('channel')}"
                turns = _ami_turns(annotations, f"{name}.{listed_speaker.get('nxt_agent')}", speaker, language)
                theirs.setdefault(speaker, []).extend(Stretch(speaker, name, (turn,), headset) for turn in turns)

    def speech(stretch: Stretch) -> np.ndarray:
        samples, _ = soundfile.read(
            folder / "audio" / f"{stretch.headset}.wav",
            start=round(stretch.start_s * SOURCE_RATE),
            stop=round(stretch.end_s * SOURCE_RATE),
            dtype="float64",
        )
        return np.asarray(samples)

    return theirs, speech


def _ami_turns(annotations: zipfile.ZipFile, agent: str, speaker: str, language: str) -> list[Turn]:
    words: dict[str, Word | None] = {}
    order: list[str] = []
    for element in ElementTree.fromstring(annotations.read(f"words/{agent}.words.xml")):
        element_id = element.get(f"{AMI_NITE}id", "")
        order.append(element_id)
        start, end = element.get("starttime"), element.get("endtime")
        if element.tag == "w" and element.get("punc") != "true":
            words[element_id] = Word(element.text or "", float(start), float(end)) if start and end else None
    turns = []
    for segment in ElementTree.fromstring(annotations.read(f"segments/{agent}.segments.xml")).iter("segment"):
        child = segment.find(f"{AMI_NITE}child")
        reached = re.findall(r"id\(([^)]+)\)", child.get("href", "") if child is not None else "")
        if not reached:
            continue
        said = [words[one] for one in order[order.index(reached[0]) : order.index(reached[-1]) + 1] if one in words]
        timed = [word for word in said if word is not None]
        if timed and len(timed) == len(said):
            turns.append(Turn(speaker, timed[0].start_s, timed[-1].end_s, tuple(timed), language))
    return sorted(turns, key=lambda turn: turn.start_s)


def keep(shelf: HomeShelf, fingerprint: str, description: bytes, clips: list[dict[str, Any]], making: Path) -> None:
    """On the Home shelf, its description last, so a set whose description is kept is whole; and on this Mac."""
    for clip in clips:
        for phone in clip["phones"]:
            shelf.put(f"{SETS}{fingerprint}/{phone['file']}", (making / phone["file"]).read_bytes())
    shelf.put(f"{SETS}{fingerprint}/{DESCRIPTION}", description)
    (making / DESCRIPTION).write_bytes(description)
    shutil.rmtree(making.parent / fingerprint, ignore_errors=True)
    making.rename(making.parent / fingerprint)


def _speaking(
    samples: int, placed: list[Placed], speech_of: Callable[[Stretch], np.ndarray], level: float
) -> np.ndarray:
    """One Speaker's speech in `placed`, each stretch where it is placed, faded in and out, at the loudness `level`."""
    audio = np.zeros(samples)
    fade = round(FADE_SECONDS * SOURCE_RATE)
    talking = np.zeros(samples, dtype=bool)
    for one in placed:
        speech = speech_of(one.stretch)
        ramp = np.minimum(1.0, np.minimum(np.arange(len(speech)) + 1, np.arange(len(speech))[::-1] + 1) / fade)
        begin = round(one.at_s * SOURCE_RATE)
        speech = speech[: samples - begin]
        audio[begin : begin + len(speech)] += speech * ramp[: len(speech)]
        talking[begin : begin + len(speech)] = True
    loudness = float(np.sqrt(np.mean(audio[talking] ** 2))) if talking.any() else 0.0
    return audio * (level / loudness) if loudness else audio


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
