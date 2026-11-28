"""Composing one Test clip from its recipe and seed (ADRs 63, 64, 65): real turns dealt to a table of people in a
simulated room, heard by raw simulated Phones on their own made-up clocks."""

from collections import Counter
from dataclasses import dataclass
from typing import Any

import numpy as np
import pyroomacoustics as pra
from scipy.signal import lfilter, resample_poly

from voicewell.bench.test_clip_set.definitions import (
    PHONE_RATE,
    SOURCE_RATE,
    AnswerLine,
    Recipe,
    SourcePerson,
    Span,
    Turn,
    Word,
)

# Every number in this module is an unmeasured starting value, judged by listening and moved by pull request
# (spec #58, ADR 61); none is measured yet.

# A turn this short with this few words is a short reply, dealt inside someone else's turn (ADR 64).
BACKCHANNEL_SECONDS = 1.0
BACKCHANNEL_WORDS = 2
# The table's usual talking level at each person's mouth, as the RMS of their speech, full scale being 1.
TALKING_LEVEL = 0.05
# The loudest sample of a clip's loudest Phone, so no Phone clips (full scale being 1).
LOUDEST = 0.5
# Seated heads, the table top and how far each person sits from its edge, in metres.
HEAD_HEIGHT = 1.2
TABLE_HEIGHT = 0.75
SEAT_DISTANCE = 0.35
# Each turn's edges fade in and out over this long, in seconds, so a cut never clicks.
FADE_SECONDS = 0.01


@dataclass(frozen=True)
class ComposedPhone:
    """One simulated Phone's audio as it sends it, at PHONE_RATE, and its made-up clock.

    Its own clock reads `offset_s + t * (1 + drift_ppm / 1e6)` at clip time `t`. It taps to record at clip time
    `joins_at_s`, which its clock reads as `taps_at_s`, and each sample follows at PHONE_RATE on that clock.
    `missing` lists the stretches it never sends, in seconds of its own audio; they hold silence.
    """

    audio: np.ndarray
    taps_at_s: float
    joins_at_s: float
    offset_s: float
    drift_ppm: float
    missing: tuple[Span, ...]


@dataclass(frozen=True)
class ComposedClip:
    """One composed Test clip: each Phone in order, the first being the reference, and the Answer key in clip time,
    which is the reference Phone's own time (ADR 22)."""

    phones: list[ComposedPhone]
    answer_key: list[AnswerLine]
    # Where everything was, for anyone listening to or checking the clip: the room, the seats, the Phones and turns.
    layout: dict[str, Any]


@dataclass(frozen=True)
class _Dealt:
    """One main turn in the order dealt, with the pause drawn before it and any short reply dealt inside it."""

    seat: int
    turn: Turn
    gap_s: float
    reply: tuple[int, Turn, float] | None


def compose(recipe: Recipe, seed: int, sources: list[SourcePerson]) -> ComposedClip:
    """One Test clip of `recipe`'s Scenario, decided by `seed` and `sources` alone."""
    rng = np.random.default_rng(seed)
    pool = [person for person in sources if person.meeting in recipe.source_meetings]
    seated = _seat(rng, pool, int(rng.integers(recipe.people[0], recipe.people[1] + 1)))
    placed = _deal(rng, recipe, seated, _meeting_gaps(pool))

    room_size = [float(rng.uniform(*side)) for side in recipe.room_metres]
    reverberation = float(rng.uniform(*recipe.reverberation_seconds))
    absorption, reflections = pra.inverse_sabine(reverberation, room_size)
    room = pra.ShoeBox(room_size, fs=SOURCE_RATE, materials=pra.Material(absorption), max_order=reflections)
    samples = round(recipe.clip_seconds * SOURCE_RATE)
    seats = _seats(rng, room_size, len(seated))
    for seat, person in enumerate(seated):
        level = TALKING_LEVEL * _gain(rng.uniform(*recipe.talker_level_db))
        track = _track(samples, [(turn, at) for who, turn, at in placed if who == seat], person, level)
        room.add_source(seats[seat], signal=track)
    hum_spot = _by_a_wall(rng, room_size)
    room.add_source(hum_spot, signal=_hum(rng, samples, TALKING_LEVEL * _gain(rng.uniform(*recipe.room_noise_db))))
    phone_count = int(rng.integers(recipe.phones[0], recipe.phones[1] + 1))
    phone_spots = _on_the_table(rng, room_size, len(seated), phone_count)
    room.add_microphone_array(np.array(phone_spots).T)
    room.simulate()
    heard = resample_poly(room.mic_array.signals[:, :samples], PHONE_RATE // SOURCE_RATE, 1, axis=1)
    sensitivity = np.array([_gain(db) for db in rng.uniform(*recipe.phone_sensitivity_db, size=phone_count)])
    heard = heard * sensitivity[:, None]
    heard *= LOUDEST / max(float(np.abs(heard).max()), 1e-9)

    phones = _phones(rng, recipe, heard)
    answer_key = [
        AnswerLine(
            seated[seat].person,
            round(at, 3),
            round(at + turn.end_s - turn.start_s, 3),
            tuple(
                Word(word.text, round(at + word.start_s - turn.start_s, 3), round(at + word.end_s - turn.start_s, 3))
                for word in turn.words
            ),
        )
        for seat, turn, at in sorted(placed, key=lambda one: one[2])
    ]
    layout = {
        "room_metres": [round(side, 3) for side in room_size],
        "reverberation_seconds": round(reverberation, 3),
        "people": [
            {"person": person.person, "meeting": person.meeting, "seat": [round(x, 3) for x in seats[seat]]}
            for seat, person in enumerate(seated)
        ],
        "phones": [[round(x, 3) for x in spot] for spot in phone_spots],
        "hum": [round(x, 3) for x in hum_spot],
        "overlap_share": round(_overlap(placed, recipe.clip_seconds), 3),
        "turns": [
            {"person": seated[seat].person, "from_s": turn.start_s, "to_s": turn.end_s, "at_s": round(at, 3)}
            for seat, turn, at in sorted(placed, key=lambda one: one[2])
        ],
    }
    return ComposedClip(phones, answer_key, layout)


def _seat(rng: np.random.Generator, pool: list[SourcePerson], count: int) -> list[SourcePerson]:
    """`count` different people, each from one of their meetings, spread over as many meetings as they allow."""
    by_person: dict[str, list[SourcePerson]] = {}
    for person in sorted(pool, key=lambda one: (one.person, one.meeting)):
        by_person.setdefault(person.person, []).append(person)
    names = sorted(by_person)
    seated: list[SourcePerson] = []
    meetings: Counter[str] = Counter()
    for index in rng.choice(len(names), size=count, replace=False):
        options = by_person[names[index]]
        fewest = min(meetings[option.meeting] for option in options)
        least_used = [option for option in options if meetings[option.meeting] == fewest]
        chosen = least_used[int(rng.integers(len(least_used)))]
        meetings[chosen.meeting] += 1
        seated.append(chosen)
    return seated


def _meeting_gaps(pool: list[SourcePerson]) -> np.ndarray:
    """Every pause, or overlap as a negative pause, between one person's turn and the next person's in the Source
    meetings, in seconds, so dealt turns start from the meetings' own timing (ADR 64)."""
    gaps = []
    for meeting in sorted({person.meeting for person in pool}):
        turns = sorted(
            (turn.start_s, turn.end_s, person.person)
            for person in pool
            if person.meeting == meeting
            for turn in person.turns
        )
        gaps += [after[0] - before[1] for before, after in zip(turns, turns[1:], strict=False) if before[2] != after[2]]
    clipped: np.ndarray = np.clip(np.array(gaps, dtype=float), -2.0, 3.0)
    return clipped


def _is_reply(turn: Turn) -> bool:
    return turn.end_s - turn.start_s <= BACKCHANNEL_SECONDS and len(turn.words) <= BACKCHANNEL_WORDS


def _deal(
    rng: np.random.Generator, recipe: Recipe, seated: list[SourcePerson], gaps: np.ndarray
) -> list[tuple[int, Turn, float]]:
    """Deals whole turns among the seated people, with uneven shares, and places them in clip time with their pauses
    pushed toward the clip's level of talking over each other (ADR 64). Each is (seat, turn, clip second it starts)."""
    shares = rng.dirichlet(np.ones(len(seated)))
    turns_left = [[turn for turn in person.turns if not _is_reply(turn)] for person in seated]
    replies_left = [[turn for turn in person.turns if _is_reply(turn)] for person in seated]
    for left in turns_left + replies_left:
        rng.shuffle(left)
    dealt: list[_Dealt] = []
    dealt_seconds = 0.0
    previous = -1
    while dealt_seconds < 2 * recipe.clip_seconds:
        free = [seat for seat in range(len(seated)) if seat != previous and turns_left[seat]]
        if not free:
            break
        weights = shares[free] / shares[free].sum()
        seat = free[int(rng.choice(len(free), p=weights))]
        turn = turns_left[seat].pop()
        reply = None
        if turn.end_s - turn.start_s >= 3 and rng.random() < recipe.backchannel_share:
            repliers = [other for other in range(len(seated)) if other != seat and replies_left[other]]
            if repliers:
                other = repliers[int(rng.integers(len(repliers)))]
                reply = (other, replies_left[other].pop(), float(rng.random()))
        dealt.append(_Dealt(seat, turn, float(rng.choice(gaps)), reply))
        dealt_seconds += turn.end_s - turn.start_s
        previous = seat
    target = rng.uniform(*recipe.overlap_share)
    candidates = [_place(dealt, push, recipe.clip_seconds) for push in np.linspace(-3.0, 3.0, 61)]
    return min(candidates, key=lambda placed: abs(_overlap(placed, recipe.clip_seconds) - target))


def _place(dealt: list[_Dealt], push: float, clip_seconds: float) -> list[tuple[int, Turn, float]]:
    """The dealt turns placed with every pause shortened by `push` seconds. A turn that would run past the clip's end
    is passed over, so a shorter one after it can still fill the clip."""
    placed: list[tuple[int, Turn, float]] = []
    ends: dict[int, float] = {}
    start = end = 0.5
    for one in dealt:
        length = one.turn.end_s - one.turn.start_s
        # A turn never starts within half a second of the last one, nor before its own person has finished.
        at = max(end + one.gap_s - push, start + 0.5, ends.get(one.seat, 0.0) + 0.2) if placed else 0.5
        if at + length > clip_seconds - 0.3:
            continue
        start, end = at, at + length
        placed.append((one.seat, one.turn, start))
        ends[one.seat] = end
        if one.reply:
            other, reply, where = one.reply
            spare = length - 2.0 - (reply.end_s - reply.start_s)
            at = start + 1.0 + where * spare
            if spare > 0 and at > ends.get(other, 0.0) + 0.2:
                placed.append((other, reply, at))
                ends[other] = at + reply.end_s - reply.start_s
    return placed


def _overlap(placed: list[tuple[int, Turn, float]], clip_seconds: float) -> float:
    """The share of the clip's speaking time, in hundredths of a second, with two or more people talking."""
    talking = np.zeros(round(clip_seconds * 100) + 1, dtype=int)
    for _, turn, at in placed:
        talking[round(at * 100) : round((at + turn.end_s - turn.start_s) * 100)] += 1
    speaking = int((talking >= 1).sum())
    return int((talking >= 2).sum()) / speaking if speaking else 0.0


def _track(samples: int, turns: list[tuple[Turn, float]], person: SourcePerson, level: float) -> np.ndarray:
    """One person's speech alone through the clip, each turn at its place, at `level` RMS while they talk."""
    track = np.zeros(samples)
    fade = round(FADE_SECONDS * SOURCE_RATE)
    talking = np.zeros(samples, dtype=bool)
    for turn, at in turns:
        speech = np.asarray(person.speech(turn.start_s, turn.end_s), dtype=float)
        ramp = np.minimum(1.0, np.minimum(np.arange(len(speech)) + 1, np.arange(len(speech))[::-1] + 1) / fade)
        begin = round(at * SOURCE_RATE)
        track[begin : begin + len(speech)] += speech * ramp
        talking[begin : begin + len(speech)] = True
    loudness = float(np.sqrt(np.mean(track[talking] ** 2))) if talking.any() else 0.0
    return track * (level / loudness) if loudness else track


def _hum(rng: np.random.Generator, samples: int, level: float) -> np.ndarray:
    """A faint room hum at `level` RMS: mains hum and a fan's low rumble."""
    time = np.arange(samples) / SOURCE_RATE
    mains = float(rng.choice([50.0, 60.0]))
    hum = sum(
        np.sin(2 * np.pi * mains * harmonic * time + rng.uniform(0, 2 * np.pi)) / harmonic for harmonic in (1, 2, 3)
    )
    rumble = lfilter([0.02], [1, -0.98], rng.normal(size=samples))
    sound = np.asarray(hum) * 0.3 + rumble / max(float(np.std(rumble)), 1e-9)
    return sound * (level / float(np.sqrt(np.mean(sound**2))))


def _table(room_size: list[float], people: int) -> tuple[float, float, float, float]:
    """The table at the room's middle, long enough for `people`: its middle, and half its length and width."""
    return room_size[0] / 2, room_size[1] / 2, max(0.8, 0.3 * np.ceil(people / 2)), 0.5


def _seats(rng: np.random.Generator, room_size: list[float], people: int) -> list[list[float]]:
    """Each person's head, spread evenly around the table's edge in a random order."""
    x, y, half_length, half_width = _table(room_size, people)
    out_length, out_width = half_length + SEAT_DISTANCE, half_width + SEAT_DISTANCE
    perimeter = 4 * (out_length + out_width)
    start = rng.uniform(0, perimeter)
    heads = []
    for seat in rng.permutation(people):
        along = (start + seat * perimeter / people + rng.uniform(-0.1, 0.1)) % perimeter
        for side_x, side_y, length in (
            ((-1, 1), (-1, -1), 2 * out_length),
            ((1, 1), (-1, 1), 2 * out_width),
            ((1, -1), (1, 1), 2 * out_length),
            ((-1, -1), (1, -1), 2 * out_width),
        ):
            if along <= length:
                share = along / length
                heads.append(
                    [
                        x + out_length * (side_x[0] + (side_x[1] - side_x[0]) * share),
                        y + out_width * (side_y[0] + (side_y[1] - side_y[0]) * share),
                        HEAD_HEIGHT,
                    ]
                )
                break
            along -= length
    return heads


def _on_the_table(rng: np.random.Generator, room_size: list[float], people: int, phones: int) -> list[list[float]]:
    """Phones lying at random spots on the table, none belonging to anyone (ADR 63)."""
    x, y, half_length, half_width = _table(room_size, people)
    return [
        [x + rng.uniform(-1, 1) * (half_length - 0.1), y + rng.uniform(-1, 1) * (half_width - 0.1), TABLE_HEIGHT + 0.01]
        for _ in range(phones)
    ]


def _by_a_wall(rng: np.random.Generator, room_size: list[float]) -> list[float]:
    """A spot a little way out from one of the room's walls."""
    spot = [rng.uniform(0.3, room_size[0] - 0.3), rng.uniform(0.3, room_size[1] - 0.3), rng.uniform(0.3, 2.2)]
    wall = int(rng.integers(2))
    spot[wall] = 0.3 if rng.random() < 0.5 else room_size[wall] - 0.3
    return spot


def _phones(rng: np.random.Generator, recipe: Recipe, heard: np.ndarray) -> list[ComposedPhone]:
    """Each Phone's audio as it sends it: from its tap, on its own made-up clock, with its own hiss and any gap. The
    first is the reference: on the clip's own clock, from its start (ADR 22)."""
    count = len(heard)
    joins = np.concatenate([[0.0], rng.uniform(0, 1, count - 1)])
    if rng.random() < recipe.late_phones_share:
        late = min(int(rng.integers(recipe.late_phones[0], recipe.late_phones[1] + 1)), count - 1)
        for phone in rng.choice(np.arange(1, count), size=late, replace=False):
            joins[phone] = rng.uniform(*recipe.late_by_clip_share) * recipe.clip_seconds
    offsets = np.concatenate([[0.0], rng.uniform(*recipe.phone_offset_seconds, count - 1)])
    drifts = np.concatenate([[0.0], rng.uniform(*recipe.phone_drift_ppm, count - 1)])
    gapped = int(rng.integers(count)) if rng.random() < recipe.gap_share else -1
    clip_time = np.arange(heard.shape[1]) / PHONE_RATE
    phones = []
    for phone in range(count):
        rate = PHONE_RATE * (1 + drifts[phone] / 1e6)
        sent = int((recipe.clip_seconds - joins[phone]) * rate)
        audio = np.interp(joins[phone] + np.arange(sent) / rate, clip_time, heard[phone])
        audio += rng.normal(0, _gain(rng.uniform(*recipe.phone_hiss_dbfs)), sent)
        missing: tuple[Span, ...] = ()
        if phone == gapped:
            length = rng.uniform(*recipe.gap_seconds)
            begin = rng.uniform(0, max(0.0, sent / PHONE_RATE - length))
            missing = ((round(begin, 3), round(begin + length, 3)),)
            audio[round(missing[0][0] * PHONE_RATE) : round(missing[0][1] * PHONE_RATE)] = 0
        phones.append(
            ComposedPhone(
                np.clip(np.round(audio * 32767), -32768, 32767).astype(np.int16),
                taps_at_s=round(float(offsets[phone] + joins[phone] * (1 + drifts[phone] / 1e6)), 6),
                joins_at_s=round(float(joins[phone]), 6),
                offset_s=round(float(offsets[phone]), 6),
                drift_ppm=round(float(drifts[phone]), 3),
                missing=missing,
            )
        )
    return phones


def _gain(db: float) -> float:
    """How many times larger a signal `db` decibels louder is."""
    return float(10 ** (db / 20))
