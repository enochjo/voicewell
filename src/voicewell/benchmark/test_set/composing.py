"""Composes a Clip: Speakers' speech played from their seats in a simulated room, as each Phone on its table hears it."""

import hashlib
import io
from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace

import numpy as np
import pyroomacoustics as pra
import soundfile
from scipy.signal import lfilter, resample_poly

from voicewell.benchmark.test_set import ClipPhone, ComposedClip, Turn, Word
from voicewell.benchmark.test_set.meetings import SOURCE_RATE, Placed, Stretch
from voicewell.played_table import SimulatedPhone

PHONE_RATE = SimulatedPhone.rate
_LAST_HEARD_FOR_SECONDS = 1.0

# The room and the Phones, as the English Test set's Clips were composed.
_TALKING_LEVEL = 0.05
_FADE_SECONDS = 0.01
_HEAD_HEIGHT = 1.2
_TABLE_HEIGHT = 0.75
_SEAT_DISTANCE = 0.35
_TABLE_HALF_WIDTH = 0.5
_TABLE_HALF_LENGTH_A_PAIR = 0.3
_TABLE_HALF_LENGTH_LEAST = 0.8
_SEAT_STRAY = 0.1
_PHONE_FROM_THE_EDGE = 0.1
_PHONE_MIC_HEIGHT = 0.01
_OUT_FROM_A_WALL = 0.3
_BY_A_WALL_HEIGHT = (0.3, 2.2)
_EITHER_WALL_SHARE = 0.5
_MAINS_HERTZ = (50.0, 60.0)
_HUM_HARMONICS = (1, 2, 3)
_MAINS_SHARE = 0.3
_RUMBLE_KEEPS = 0.02
_RUMBLE_HOLDS = 0.98
_LOUDEST = 0.5
_TAPS_IN_WITHIN_SECONDS = 1.0

# The ordinary simulated room and its Phones' own settings, each the least and most one is drawn between, judged by listening.
_ROOM_METRES = ((5.0, 8.0), (4.0, 6.0), (2.5, 3.2))
_REVERBERATION_SECONDS = (0.3, 0.5)
_TALKER_LEVEL_DB = (-4.0, 4.0)
_ROOM_NOISE_DB = (-45.0, -35.0)
_PHONE_SENSITIVITY_DB = (-3.0, 3.0)
_PHONE_HISS_DBFS = (-75.0, -65.0)
_PHONE_OFFSET_SECONDS = (-0.08, 0.21)
_PHONE_DRIFT_PPM = (-100.0, 100.0)
_ROUND_TRIP_SECONDS = (0.02, 0.2)
# In this share of Clips, some Phones tap in late, by a share of the Clip.
_LATE_PHONES_SHARE = 0.5
_LATE_PHONES = (1, 3)
_LATE_BY_CLIP_SHARE = (0.05, 0.5)

type _Spot = list[float]


def compose(
    name: str, seed: int, plan: Sequence[Placed], phones: int, speech: Callable[[Stretch], np.ndarray]
) -> ComposedClip:
    """The Clip `name` of `plan`, heard by `phones` Phones, alike each time for one `seed`; each stretch's speech, as `speech`
    gives it, between -1 and 1."""
    rng = np.random.default_rng(seed)
    people = sorted({placed.stretch.speaker for placed in plan})
    # The last placed, or one it talks over that ends later.
    clip_seconds = max(placed.end_s for placed in plan) + _LAST_HEARD_FOR_SECONDS
    samples = round(clip_seconds * SOURCE_RATE)
    room_size = [float(rng.uniform(*side)) for side in _ROOM_METRES]
    reverberation = float(rng.uniform(*_REVERBERATION_SECONDS))
    absorption, reflections = pra.inverse_sabine(reverberation, room_size)
    room = pra.ShoeBox(room_size, fs=SOURCE_RATE, materials=pra.Material(absorption), max_order=reflections)
    phone_spots = _on_the_table(rng, room_size, len(people), phones)
    seats = _seats(rng, room_size, len(people))
    levels_db = [float(rng.uniform(*_TALKER_LEVEL_DB)) for _ in people]
    for seat, speaker in enumerate(people):
        mine = [placed for placed in plan if placed.stretch.speaker == speaker]
        room.add_source(seats[seat], signal=_speaking(samples, mine, speech, _TALKING_LEVEL * _gain(levels_db[seat])))
    hum_spot, hum = _room_hum(rng, room_size, samples)
    room.add_source(hum_spot, signal=hum)
    room.add_microphone_array(np.array(phone_spots).T)
    room.simulate()
    heard: np.ndarray = resample_poly(room.mic_array.signals[:, :samples], PHONE_RATE // SOURCE_RATE, 1, axis=1)
    heard *= np.array([_gain(db) for db in rng.uniform(*_PHONE_SENSITIVITY_DB, size=len(heard))])[:, None]
    heard *= _LOUDEST / float(np.abs(heard).max())
    return ComposedClip(
        name,
        tuple(_as_placed(placed) for placed in sorted(plan, key=lambda placed: placed.at_s)),
        tuple(_recorded_by_phones(rng, heard, clip_seconds, name)),
        {
            speaker: {
                "meeting": next(placed.stretch.meeting for placed in plan if placed.stretch.speaker == speaker),
                "seat": _rounded(seats[seat]),
                "nearest_phone_metres": round(min(_distance(seats[seat], spot) for spot in phone_spots), 3),
                "level_db": round(levels_db[seat], 2),
            }
            for seat, speaker in enumerate(people)
        },
        {
            "room_metres": _rounded(room_size),
            "reverberation_seconds": round(reverberation, 3),
            "phones": [_rounded(spot) for spot in phone_spots],
            "hum": _rounded(hum_spot),
            "turns": [
                {
                    "speaker": placed.stretch.speaker,
                    "from_s": placed.stretch.start_s,
                    "to_s": placed.stretch.end_s,
                    "at_s": round(placed.at_s, 3),
                }
                for placed in plan
            ],
        },
        {"seed": seed},
    )


def _as_placed(placed: Placed) -> Turn:
    """The Turn of `placed`, timed from its Clip's start."""
    turn, later = placed.stretch.turn, placed.at_s - placed.stretch.start_s
    words = tuple(Word(word.text, round(later + word.start_s, 3), round(later + word.end_s, 3)) for word in turn.words)
    return Turn(turn.speaker, round(later + turn.start_s, 3), round(later + turn.end_s, 3), words, turn.language)


def _speaking(
    samples: int, placed: Sequence[Placed], speech_of: Callable[[Stretch], np.ndarray], level: float
) -> np.ndarray:
    """One Speaker's speech in `placed`, each stretch where it is placed, faded in and out, at the loudness `level`."""
    audio = np.zeros(samples)
    fade = round(_FADE_SECONDS * SOURCE_RATE)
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
    half_length = max(_TABLE_HALF_LENGTH_LEAST, _TABLE_HALF_LENGTH_A_PAIR * np.ceil(people / 2))
    return room_size[0] / 2, room_size[1] / 2, half_length, _TABLE_HALF_WIDTH


def _seats(rng: np.random.Generator, room_size: list[float], people: int) -> list[_Spot]:
    x, y, half_length, half_width = _table(room_size, people)
    out_length, out_width = half_length + _SEAT_DISTANCE, half_width + _SEAT_DISTANCE
    perimeter = 4 * (out_length + out_width)
    start = rng.uniform(0, perimeter)
    heads: dict[int, _Spot] = {}
    for place, seat in enumerate(rng.permutation(people)):
        along = (start + place * perimeter / people + rng.uniform(-_SEAT_STRAY, _SEAT_STRAY)) % perimeter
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
                    _HEAD_HEIGHT,
                ]
                break
            along -= length
    return [heads[seat] for seat in range(people)]


def _on_the_table(rng: np.random.Generator, room_size: list[float], people: int, phones: int) -> list[_Spot]:
    x, y, half_length, half_width = _table(room_size, people)
    return [
        [
            x + rng.uniform(-1, 1) * (half_length - _PHONE_FROM_THE_EDGE),
            y + rng.uniform(-1, 1) * (half_width - _PHONE_FROM_THE_EDGE),
            _TABLE_HEIGHT + _PHONE_MIC_HEIGHT,
        ]
        for _ in range(phones)
    ]


def _room_hum(rng: np.random.Generator, room_size: list[float], samples: int) -> tuple[_Spot, np.ndarray]:
    spot = [
        rng.uniform(_OUT_FROM_A_WALL, room_size[0] - _OUT_FROM_A_WALL),
        rng.uniform(_OUT_FROM_A_WALL, room_size[1] - _OUT_FROM_A_WALL),
        rng.uniform(*_BY_A_WALL_HEIGHT),
    ]
    wall = int(rng.integers(2))
    spot[wall] = _OUT_FROM_A_WALL if rng.random() < _EITHER_WALL_SHARE else room_size[wall] - _OUT_FROM_A_WALL
    level = _TALKING_LEVEL * _gain(rng.uniform(*_ROOM_NOISE_DB))
    time = np.arange(samples) / SOURCE_RATE
    mains = float(rng.choice(_MAINS_HERTZ))
    hum = sum(
        np.sin(2 * np.pi * mains * harmonic * time + rng.uniform(0, 2 * np.pi)) / harmonic
        for harmonic in _HUM_HARMONICS
    )
    rumble = lfilter([_RUMBLE_KEEPS], [1, -_RUMBLE_HOLDS], rng.normal(size=samples))
    sound = np.asarray(hum) * _MAINS_SHARE + rumble / float(np.std(rumble))
    return spot, sound * (level / float(np.sqrt(np.mean(sound**2))))


def _recorded_by_phones(
    rng: np.random.Generator, heard: np.ndarray, clip_seconds: float, clip: str
) -> Iterator[tuple[ClipPhone, bytes]]:
    """Each Phone of the Clip named `clip`, with its Recording, of what it `heard`. The first is the reference: on the Clip's own
    clock, from its start."""
    count = len(heard)
    joins = np.concatenate([[0.0], rng.uniform(0, _TAPS_IN_WITHIN_SECONDS, count - 1)])
    if rng.random() < _LATE_PHONES_SHARE:
        late = min(int(rng.integers(_LATE_PHONES[0], _LATE_PHONES[1] + 1)), count - 1)
        for phone in rng.choice(np.arange(1, count), size=late, replace=False):
            joins[phone] = rng.uniform(*_LATE_BY_CLIP_SHARE) * clip_seconds
    offsets = np.concatenate([[0.0], rng.uniform(*_PHONE_OFFSET_SECONDS, count - 1)])
    drifts = np.concatenate([[0.0], rng.uniform(*_PHONE_DRIFT_PPM, count - 1)])
    clip_time = np.arange(heard.shape[1]) / PHONE_RATE
    recorded = []
    for phone in range(count):
        offset, drift = round(float(offsets[phone]), 6), round(float(drifts[phone]), 3)
        simulated = SimulatedPhone(clock_offset=offset, drift_ppm=drift, round_trips=_ROUND_TRIP_SECONDS)
        # It taps when the Clip reaches its join, whatever its own clock reads then.
        taps_at = round(float(simulated.own_clock(joins[phone])), 6)
        moments = simulated.moments_of(np.arange(simulated.heard_by(clip_seconds, taps_at)), taps_at)
        audio = np.interp(moments, clip_time, heard[phone])
        audio += rng.normal(0, _gain(rng.uniform(*_PHONE_HISS_DBFS)), len(audio))
        samples = np.clip(np.round(audio * 32767), -32768, 32767).astype(np.int16)
        recorded.append((samples, taps_at, simulated))
    # Each Phone's seed for its timing checks' draws, drawn after everything else, so it moves no sound.
    for number, seed in enumerate(rng.integers(2**32, size=count), start=1):
        samples, taps_at, simulated = recorded[number - 1]
        flac = io.BytesIO()
        soundfile.write(flac, samples, PHONE_RATE, format="FLAC", subtype="PCM_16")
        content = flac.getvalue()
        file = f"{clip}/phone-{number}.flac"
        sha256 = hashlib.sha256(content).hexdigest()
        yield ClipPhone(f"phone-{number}", file, sha256, taps_at, replace(simulated, seed=int(seed))), content


def _rounded(metres: Sequence[float]) -> list[float]:
    return [round(each, 3) for each in metres]


def _distance(one: _Spot, other: _Spot) -> float:
    return float(np.linalg.norm(np.subtract(one, other)))


def _gain(db: float) -> float:
    return float(10 ** (db / 20))
