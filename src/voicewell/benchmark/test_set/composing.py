import hashlib
import io
import math
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, replace

import numpy as np
import numpy.typing as npt
import pyroomacoustics as pra
import soundfile
from scipy.signal import lfilter, resample_poly

from voicewell.benchmark.test_set import ClipPhone, ComposedClip, Turn, Word
from voicewell.benchmark.test_set.meetings import SOURCE_RATE, Placed, Sound, Stretch
from voicewell.played_table import MIC_RATE, SimulatedPhone

_LAST_HEARD_FOR_SECONDS = 1.0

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

_ROOM_METRES = ((5.0, 8.0), (4.0, 6.0), (2.5, 3.2))
_REVERBERATION_SECONDS = (0.3, 0.5)
_TALKER_LEVEL_DB = (-4.0, 4.0)
_ROOM_NOISE_DB = (-45.0, -35.0)
_PHONE_SENSITIVITY_DB = (-3.0, 3.0)
_PHONE_HISS_DBFS = (-75.0, -65.0)
_PHONE_OFFSET_SECONDS = (-0.08, 0.21)
_PHONE_DRIFT_PPM = (-100.0, 100.0)
_ROUND_TRIP_SECONDS = (0.02, 0.2)
_LATE_PHONES_SHARE = 0.5
_LATE_PHONES = (1, 3)
_LATE_BY_CLIP_SHARE = (0.05, 0.5)

type _Spot = Sequence[float]


@dataclass(frozen=True)
class _Talker:
    speaker: str
    seat: _Spot
    level_db: float


@dataclass(frozen=True)
class _Room:
    metres: _Spot
    reverberation_seconds: float
    phones: tuple[_Spot, ...]
    talkers: tuple[_Talker, ...]


@dataclass(frozen=True)
class _Source:
    spot: _Spot
    sound: Sound


def compose(
    name: str, seed: int, plan: Sequence[Placed], *, phones: int, speech: Callable[[Stretch], Sound]
) -> ComposedClip:
    rng = np.random.default_rng(seed)
    clip_seconds = max(placed.end_s for placed in plan) + _LAST_HEARD_FOR_SECONDS
    samples = round(clip_seconds * SOURCE_RATE)
    room = _a_room(rng, sorted({placed.stretch.speaker for placed in plan}), phones=phones)
    hum = _room_hum(rng, room.metres, samples)
    talking = [_talking(talker, plan, speech, samples=samples) for talker in room.talkers]
    heard = _heard_at_the_phones(room, (*talking, hum))
    heard *= np.array([_gain(db) for db in rng.uniform(*_PHONE_SENSITIVITY_DB, size=len(heard))])[:, None]
    heard *= _LOUDEST / float(np.abs(heard).max())
    return ComposedClip(
        name,
        tuple(_as_placed(placed) for placed in sorted(plan, key=lambda placed: placed.at_s)),
        tuple(_recorded_by_phones(rng, heard, name, clip_seconds=clip_seconds)),
        {
            talker.speaker: {
                "meeting": next(placed.stretch.meeting for placed in plan if placed.stretch.speaker == talker.speaker),
                "seat": _rounded(talker.seat),
                "nearest_phone_metres": round(min(_distance(talker.seat, spot) for spot in room.phones), 3),
                "level_db": round(talker.level_db, 2),
            }
            for talker in room.talkers
        },
        {
            "room_metres": _rounded(room.metres),
            "reverberation_seconds": round(room.reverberation_seconds, 3),
            "phones": [_rounded(spot) for spot in room.phones],
            "hum": _rounded(hum.spot),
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


def _a_room(rng: np.random.Generator, people: Sequence[str], *, phones: int) -> _Room:
    metres = [float(rng.uniform(*side)) for side in _ROOM_METRES]
    reverberation_seconds = float(rng.uniform(*_REVERBERATION_SECONDS))
    phone_spots = _on_the_table(rng, metres, len(people), phones=phones)
    seats = _seats(rng, metres, len(people))
    levels_db = [float(rng.uniform(*_TALKER_LEVEL_DB)) for _ in people]
    talkers = tuple(_Talker(*each) for each in zip(people, seats, levels_db, strict=True))
    return _Room(metres, reverberation_seconds, tuple(phone_spots), talkers)


def _heard_at_the_phones(room: _Room, sources: Sequence[_Source]) -> Sound:
    absorption, reflections = pra.inverse_sabine(room.reverberation_seconds, room.metres)
    box = pra.ShoeBox(room.metres, fs=SOURCE_RATE, materials=pra.Material(absorption), max_order=reflections)
    for source in sources:
        box.add_source(source.spot, signal=source.sound)
    box.add_microphone_array(np.array(room.phones).T)
    box.simulate()
    samples = len(sources[0].sound)
    heard: Sound = resample_poly(box.mic_array.signals[:, :samples], MIC_RATE // SOURCE_RATE, 1, axis=1)
    return heard


def _as_placed(placed: Placed) -> Turn:
    turn, later = placed.stretch.turn, placed.at_s - placed.stretch.start_s
    words = tuple(Word(word.text, round(later + word.start_s, 3), round(later + word.end_s, 3)) for word in turn.words)
    return Turn(turn.speaker, round(later + turn.start_s, 3), round(later + turn.end_s, 3), words, turn.language)


def _talking(
    talker: _Talker, plan: Sequence[Placed], speech_of: Callable[[Stretch], Sound], *, samples: int
) -> _Source:
    audio = np.zeros(samples)
    fade = round(_FADE_SECONDS * SOURCE_RATE)
    talking = np.zeros(samples, dtype=bool)
    for one in (placed for placed in plan if placed.stretch.speaker == talker.speaker):
        speech = speech_of(one.stretch)
        ramp = np.minimum(1.0, np.minimum(np.arange(len(speech)) + 1, np.arange(len(speech))[::-1] + 1) / fade)
        begin = round(one.at_s * SOURCE_RATE)
        speech = speech[: samples - begin]
        audio[begin : begin + len(speech)] += speech * ramp[: len(speech)]
        talking[begin : begin + len(speech)] = True
    loudness = float(np.sqrt(np.mean(audio[talking] ** 2))) if talking.any() else 0.0
    level = _TALKING_LEVEL * _gain(talker.level_db)
    return _Source(talker.seat, audio * (level / loudness) if loudness else audio)


def _table_half_length(people: int) -> float:
    return max(_TABLE_HALF_LENGTH_LEAST, _TABLE_HALF_LENGTH_A_PAIR * math.ceil(people / 2))


def _seats(rng: np.random.Generator, room_size: Sequence[float], people: int) -> list[_Spot]:
    out_length, out_width = _table_half_length(people) + _SEAT_DISTANCE, _TABLE_HALF_WIDTH + _SEAT_DISTANCE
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
                    room_size[0] / 2 + out_length * (side_x[0] + (side_x[1] - side_x[0]) * share),
                    room_size[1] / 2 + out_width * (side_y[0] + (side_y[1] - side_y[0]) * share),
                    _HEAD_HEIGHT,
                ]
                break
            along -= length
    return [heads[seat] for seat in range(people)]


def _on_the_table(rng: np.random.Generator, room_size: Sequence[float], people: int, *, phones: int) -> list[_Spot]:
    reach_along, reach_across = (
        _table_half_length(people) - _PHONE_FROM_THE_EDGE,
        _TABLE_HALF_WIDTH - _PHONE_FROM_THE_EDGE,
    )
    return [
        [
            room_size[0] / 2 + rng.uniform(-1, 1) * reach_along,
            room_size[1] / 2 + rng.uniform(-1, 1) * reach_across,
            _TABLE_HEIGHT + _PHONE_MIC_HEIGHT,
        ]
        for _ in range(phones)
    ]


def _room_hum(rng: np.random.Generator, room_size: Sequence[float], samples: int) -> _Source:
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
    return _Source(spot, sound * (level / float(np.sqrt(np.mean(sound**2)))))


@dataclass(frozen=True)
class _Recording:
    samples: npt.NDArray[np.int16]
    taps_at: float
    simulated: SimulatedPhone


def _recorded_by_phones(
    rng: np.random.Generator, heard: Sound, clip: str, *, clip_seconds: float
) -> Iterator[tuple[ClipPhone, bytes]]:
    joined = _joined_at(rng, len(heard), clip_seconds)
    simulated = _with_clocks_of_their_own(rng, len(heard))
    recordings = [
        _recording(rng, sound, phone, joined_at=joined_at, clip_seconds=clip_seconds)
        for sound, phone, joined_at in zip(heard, simulated, joined, strict=True)
    ]
    seeds = rng.integers(2**32, size=len(heard))
    for number, (recording, seed) in enumerate(zip(recordings, seeds, strict=True), start=1):
        flac = io.BytesIO()
        soundfile.write(flac, recording.samples, MIC_RATE, format="FLAC", subtype="PCM_16")
        content = flac.getvalue()
        phone = ClipPhone(
            f"phone-{number}",
            f"{clip}/phone-{number}.flac",
            hashlib.sha256(content).hexdigest(),
            recording.taps_at,
            replace(recording.simulated, seed=int(seed)),
        )
        yield phone, content


def _joined_at(rng: np.random.Generator, phones: int, clip_seconds: float) -> list[float]:
    joined = np.concatenate([[0.0], rng.uniform(0, _TAPS_IN_WITHIN_SECONDS, phones - 1)])
    if rng.random() < _LATE_PHONES_SHARE:
        late = min(int(rng.integers(_LATE_PHONES[0], _LATE_PHONES[1] + 1)), phones - 1)
        for phone in rng.choice(np.arange(1, phones), size=late, replace=False):
            joined[phone] = rng.uniform(*_LATE_BY_CLIP_SHARE) * clip_seconds
    return [float(at) for at in joined]


def _with_clocks_of_their_own(rng: np.random.Generator, phones: int) -> list[SimulatedPhone]:
    offsets = np.concatenate([[0.0], rng.uniform(*_PHONE_OFFSET_SECONDS, phones - 1)])
    drifts = np.concatenate([[0.0], rng.uniform(*_PHONE_DRIFT_PPM, phones - 1)])
    return [
        SimulatedPhone(
            MIC_RATE,
            clock_offset=round(float(offset), 6),
            drift_ppm=round(float(drift), 3),
            round_trips=_ROUND_TRIP_SECONDS,
            seed=0,
        )
        for offset, drift in zip(offsets, drifts, strict=True)
    ]


def _recording(
    rng: np.random.Generator, sound: Sound, simulated: SimulatedPhone, *, joined_at: float, clip_seconds: float
) -> _Recording:
    taps_at = round(simulated.own_clock(joined_at), 6)
    moments = simulated.moments_of(np.arange(simulated.heard_by(clip_seconds, tapped_at=taps_at)), taps_at)
    audio = np.interp(moments, np.arange(len(sound)) / MIC_RATE, sound)
    audio += rng.normal(0, _gain(rng.uniform(*_PHONE_HISS_DBFS)), len(audio))
    samples = np.clip(np.round(audio * 32767), -32768, 32767).astype(np.int16)
    return _Recording(samples, taps_at, simulated)


def _rounded(metres: Sequence[float]) -> list[float]:
    return [round(each, 3) for each in metres]


def _distance(one: _Spot, other: _Spot) -> float:
    return float(np.linalg.norm(np.subtract(one, other)))


def _gain(db: float) -> float:
    return float(10 ** (db / 20))
