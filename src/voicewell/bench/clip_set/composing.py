"""Composing one Test clip from its recipe and seed (ADRs 140 and 163)."""

from collections import Counter
from dataclasses import dataclass, replace
from functools import partial

import numpy as np
import pyroomacoustics as pra
from scipy.signal import lfilter, resample_poly

from voicewell.bench.clip_set.definitions import (
    PHONE_RATE,
    SHORT_REPLY_SECONDS,
    AnswerLine,
    Clatter,
    ClatterKind,
    ComposedClip,
    ComposedPhone,
    Door,
    Layout,
    OtherTable,
    PlacedTurn,
    Recipe,
    SeatedPerson,
    Span,
    Word,
)
from voicewell.bench.clip_set.source_definitions import SOURCE_RATE, SourcePerson, Turn
from voicewell.played_table import SimulatedPhone

# Every number here is an unmeasured starting value, judged by listening (spec #58, ADR 103), but the bare
# arithmetic ones. Lengths are in seconds or metres, levels with full scale as 1.

# The table's talk.
# A backchannel, dealt only inside someone else's turn, is a Short reply of this few words (ADR 140).
BACKCHANNEL_WORDS = 2
HOLDS_A_BACKCHANNEL_SECONDS = 3.0
# Dealt to fill this many clips, so passing over turns that run past the end leaves enough.
CLIPS_DEALT = 2
SOURCE_GAP_SECONDS = (-2.0, 3.0)
# For someone who says only a line or two.
LINE_SECONDS = 6.0
LINES_SAID = (1, 2)
LINES_WITHIN_CLIP_SHARE = 0.7
EARLIEST_LINE_PLACE = 1
# Every pause is shortened by each push in turn. Up to 8 s reach Talking over each other's 30 to 40% on the Source
# meetings, where 3 s reached 24%.
PUSH_SECONDS = (-3.0, 8.0)
PUSHES_TRIED = 111
FIRST_TURN_AT_SECONDS = 0.5
BETWEEN_STARTS_SECONDS = 0.5
OWN_PAUSE_SECONDS = 0.2
BEFORE_THE_END_SECONDS = 0.3
BACKCHANNEL_AFTER_START_SECONDS = 1.0
BACKCHANNEL_BEFORE_END_SECONDS = 1.0
OVERLAP_STEPS_A_SECOND = 100
# The RMS of speech at each person's mouth.
TALKING_LEVEL = 0.05
# So a cut never clicks.
FADE_SECONDS = 0.01

# The room and where everyone sits.
HEAD_HEIGHT = 1.2
TABLE_HEIGHT = 0.75
SEAT_DISTANCE = 0.35
TABLE_HALF_WIDTH = 0.5
TABLE_HALF_LENGTH_A_PAIR = 0.3
TABLE_HALF_LENGTH_LEAST = 0.8
SEAT_STRAY = 0.1
FAR_SEAT_FROM_A_WALL = 0.4
BETWEEN_HEADS = 0.6
PHONE_FROM_THE_EDGE = 0.1
PHONE_MIC_HEIGHT = 0.01
OUT_FROM_A_WALL = 0.3
BY_A_WALL_HEIGHT = (0.3, 2.2)
EITHER_WALL_SHARE = 0.5
SPOTS_TRIED = 400

# The room's other sounds.
MAINS_HERTZ = (50.0, 60.0)
HUM_HARMONICS = (1, 2, 3)
# Against the fan's rumble.
MAINS_SHARE = 0.3
# A one-pole filter: how much of each noise sample it keeps, and how slowly it lets it go.
RUMBLE_KEEPS = 0.02
RUMBLE_HOLDS = 0.98
AWAY_FROM_THE_TABLE = 1.5
OTHER_TABLE_FROM_A_WALL = 0.8
BETWEEN_TABLES = 2.0
# The rest is cutlery.
LAUGH_SHARE = 0.4
CLINKS = (1, 4)
BETWEEN_CLINKS_SECONDS = (0.08, 0.4)
CLINK_SECONDS = 0.3
CLINK_HERTZ = (1500.0, 6500.0)
CLINK_DECAY_SECONDS = (0.02, 0.08)
CLINK_TONES = 4
CLINK_STRENGTH = (0.4, 1.0)
# A door's latch clicks, then it thuds; LATCH_LEVEL is against the thud.
LATCH_SECONDS = 0.05
LATCH_HERTZ = (2000.0, 3500.0)
LATCH_DECAY_SECONDS = (0.005, 0.01)
LATCH_TONES = 2
LATCH_LEVEL = 0.3
LATCH_TO_THUD_SECONDS = 0.03
THUD_SECONDS = 0.25
THUD_HERTZ = (60.0, 120.0)
THUD_DECAY_SECONDS = (0.04, 0.08)
THUD_TONES = 2
KNOCK_KEEPS = 0.05
KNOCK_HOLDS = 0.95
KNOCK_DECAY_SECONDS = 0.05

# The Phones.
# The loudest Phone's loudest sample, so no Phone clips.
LOUDEST = 0.5
# Unless it taps in late.
TAPS_IN_WITHIN_SECONDS = 1.0
NEAR_SILENCE = 1e-9


@dataclass(frozen=True)
class _Placed:
    seat: int
    turn: Turn
    at_s: float

    @property
    def end_s(self) -> float:
        # Added up in this order, as the Test clip set was composed, so the set stays the same to the last bit.
        return self.at_s + self.turn.end_s - self.turn.start_s


@dataclass(frozen=True)
class _Backchannel:
    """`where` is how far into the turn's spare time it lands, from 0 to 1."""

    seat: int
    turn: Turn
    where: float


@dataclass(frozen=True)
class _Dealt:
    seat: int
    turn: Turn
    gap_s: float
    backchannel: _Backchannel | None


def compose(recipe: Recipe, seed: int, sources: list[SourcePerson]) -> ComposedClip:
    """One Test clip of `recipe`'s Scenario, decided by `seed` and `sources` alone."""
    rng = np.random.default_rng(seed)
    pool = [person for person in sources if person.meeting in recipe.source_meetings]
    seated = _seat(rng, pool, _count(rng, recipe.people))
    few_lines = _some_seats(rng, len(seated), recipe.few_lines_people)
    placed = _deal(rng, recipe, seated, few_lines, _meeting_gaps(pool))

    room_size = [float(rng.uniform(*side)) for side in recipe.room_metres]
    reverberation = float(rng.uniform(*recipe.reverberation_seconds))
    absorption, reflections = pra.inverse_sabine(reverberation, room_size)
    room = pra.ShoeBox(room_size, fs=SOURCE_RATE, materials=pra.Material(absorption), max_order=reflections)
    samples = round(recipe.clip_seconds * SOURCE_RATE)
    phone_spots = _on_the_table(rng, room_size, len(seated), _count(rng, recipe.phones))
    far = _some_seats(rng, len(seated), recipe.far_people)
    seats = _seats(rng, room_size, len(seated), far, phone_spots, recipe.far_from_phones_metres)
    levels_db = _levels_db(rng, recipe, len(seated))
    for seat, person in enumerate(seated):
        track = [(one.turn, one.at_s) for one in placed if one.seat == seat]
        room.add_source(seats[seat], signal=_track(samples, track, person, TALKING_LEVEL * _gain(levels_db[seat])))
    sounds, hum, other_tables, door = _other_sounds(rng, recipe, pool, seated, room_size, samples)
    for spot, sound in sounds:
        room.add_source(spot, signal=sound)
    room.add_microphone_array(np.array(phone_spots).T)
    room.simulate()
    phones = _phones(rng, recipe, _heard(rng, recipe, room, samples))

    in_order = sorted(placed, key=lambda one: one.at_s)
    layout = Layout(
        room_metres=[round(side, 3) for side in room_size],
        reverberation_seconds=round(reverberation, 3),
        people=[
            SeatedPerson(
                person=person.person,
                meeting=person.meeting,
                seat=[round(x, 3) for x in seats[seat]],
                nearest_phone_metres=round(min(_distance(seats[seat], spot) for spot in phone_spots), 3),
                level_db=round(levels_db[seat], 2),
                says_a_line_or_two=seat in few_lines,
            )
            for seat, person in enumerate(seated)
        ],
        phones=[[round(x, 3) for x in spot] for spot in phone_spots],
        hum=hum,
        other_tables=other_tables,
        door=door,
        overlap_share=round(_overlap(placed, recipe.clip_seconds), 3),
        turns=[
            PlacedTurn(
                person=seated[one.seat].person,
                from_s=one.turn.start_s,
                to_s=one.turn.end_s,
                at_s=round(one.at_s, 3),
            )
            for one in in_order
        ],
    )
    return ComposedClip(phones, _answer_key(seated, in_order), layout)


def _levels_db(rng: np.random.Generator, recipe: Recipe, people: int) -> list[float]:
    quiet = _some_seats(rng, people, recipe.quiet_talkers)
    return [
        float(rng.uniform(*recipe.talker_level_db))
        + (float(rng.uniform(*recipe.quiet_talker_db)) if seat in quiet else 0)
        for seat in range(people)
    ]


def _heard(rng: np.random.Generator, recipe: Recipe, room: pra.ShoeBox, samples: int) -> np.ndarray:
    heard: np.ndarray = resample_poly(room.mic_array.signals[:, :samples], PHONE_RATE // SOURCE_RATE, 1, axis=1)
    sensitivity = np.array([_gain(db) for db in rng.uniform(*recipe.phone_sensitivity_db, size=len(heard))])
    heard = heard * sensitivity[:, None]
    heard *= LOUDEST / max(float(np.abs(heard).max()), NEAR_SILENCE)
    return heard


def _answer_key(seated: list[SourcePerson], in_order: list[_Placed]) -> list[AnswerLine]:
    return [
        AnswerLine(
            seated[one.seat].person,
            round(one.at_s, 3),
            round(one.end_s, 3),
            tuple(
                Word(
                    word.text,
                    round(one.at_s + word.start_s - one.turn.start_s, 3),
                    round(one.at_s + word.end_s - one.turn.start_s, 3),
                )
                for word in one.turn.words
            ),
        )
        for one in in_order
    ]


def _count(rng: np.random.Generator, between: tuple[int, int]) -> int:
    return int(rng.integers(between[0], between[1] + 1))


def _some_seats(rng: np.random.Generator, people: int, between: tuple[int, int]) -> set[int]:
    return {int(seat) for seat in rng.choice(people, _count(rng, between), replace=False)}


def _seat(rng: np.random.Generator, pool: list[SourcePerson], count: int) -> list[SourcePerson]:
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
    """Overlaps as negative pauses (ADR 140)."""
    gaps = []
    for meeting in sorted({person.meeting for person in pool}):
        turns = sorted(
            (turn.start_s, turn.end_s, person.person)
            for person in pool
            if person.meeting == meeting
            for turn in person.turns
        )
        gaps += [after[0] - before[1] for before, after in zip(turns, turns[1:], strict=False) if before[2] != after[2]]
    clipped: np.ndarray = np.clip(np.array(gaps, dtype=float), *SOURCE_GAP_SECONDS)
    return clipped


def _is_backchannel(turn: Turn) -> bool:
    return turn.seconds <= SHORT_REPLY_SECONDS and len(turn.words) <= BACKCHANNEL_WORDS


def _deal(
    rng: np.random.Generator, recipe: Recipe, seated: list[SourcePerson], few_lines: set[int], gaps: np.ndarray
) -> list[_Placed]:
    """Each seat's turns dealt in turn, backchannels inside the long ones and a line or two for the few-lines people,
    then placed at the push whose overlap comes nearest a share drawn from the recipe's."""
    shares = rng.dirichlet(np.ones(len(seated)))
    turns_left = [
        [turn for turn in person.turns if not _is_backchannel(turn) and turn.seconds <= recipe.longest_turn_seconds]
        for person in seated
    ]
    backchannels_left = [[turn for turn in person.turns if _is_backchannel(turn)] for person in seated]
    for left in turns_left + backchannels_left:
        rng.shuffle(left)
    dealt: list[_Dealt] = []
    dealt_seconds = 0.0
    previous = -1
    while dealt_seconds < CLIPS_DEALT * recipe.clip_seconds:
        free = [seat for seat in range(len(seated)) if seat not in (previous, *few_lines) and turns_left[seat]]
        if not free:
            break
        weights = shares[free] / shares[free].sum()
        seat = free[int(rng.choice(len(free), p=weights))]
        turn = turns_left[seat].pop()
        backchannel = None
        if turn.seconds >= HOLDS_A_BACKCHANNEL_SECONDS and rng.random() < recipe.backchannel_share:
            backchannellers = [
                other for other in range(len(seated)) if other not in (seat, *few_lines) and backchannels_left[other]
            ]
            if backchannellers:
                other = backchannellers[int(rng.integers(len(backchannellers)))]
                backchannel = _Backchannel(other, backchannels_left[other].pop(), float(rng.random()))
        dealt.append(_Dealt(seat, turn, float(rng.choice(gaps)), backchannel))
        dealt_seconds += turn.seconds
        previous = seat
    for seat in sorted(few_lines):
        lines = sorted(turns_left[seat], key=lambda turn: turn.seconds)
        lines = [turn for turn in lines if turn.seconds <= LINE_SECONDS] or lines[:1]
        for index in rng.choice(len(lines), min(_count(rng, LINES_SAID), len(lines)), replace=False):
            fits = np.cumsum([one.turn.seconds for one in dealt]) < LINES_WITHIN_CLIP_SHARE * recipe.clip_seconds
            where = int(rng.integers(EARLIEST_LINE_PLACE, max(EARLIEST_LINE_PLACE + 1, int(fits.sum()))))
            dealt.insert(where, _Dealt(seat, lines[index], float(rng.choice(gaps)), None))
    target = rng.uniform(*recipe.overlap_share)
    candidates = [_place(dealt, push, recipe.clip_seconds) for push in np.linspace(*PUSH_SECONDS, PUSHES_TRIED)]
    return min(candidates, key=lambda placed: abs(_overlap(placed, recipe.clip_seconds) - target))


def _place(dealt: list[_Dealt], push: float, clip_seconds: float) -> list[_Placed]:
    """A turn that would run past the clip's end is passed over, so a shorter one after it can still fill the clip."""
    placed: list[_Placed] = []
    ends: dict[int, float] = {}
    start = end = FIRST_TURN_AT_SECONDS
    for one in dealt:
        length = one.turn.seconds
        at = (
            max(end + one.gap_s - push, start + BETWEEN_STARTS_SECONDS, ends.get(one.seat, 0.0) + OWN_PAUSE_SECONDS)
            if placed
            else FIRST_TURN_AT_SECONDS
        )
        if at + length > clip_seconds - BEFORE_THE_END_SECONDS:
            continue
        start, end = at, at + length
        placed.append(_Placed(one.seat, one.turn, start))
        ends[one.seat] = end
        if one.backchannel:
            spare = (
                length
                - (BACKCHANNEL_AFTER_START_SECONDS + BACKCHANNEL_BEFORE_END_SECONDS)
                - one.backchannel.turn.seconds
            )
            backchannel = _Placed(
                one.backchannel.seat,
                one.backchannel.turn,
                start + BACKCHANNEL_AFTER_START_SECONDS + one.backchannel.where * spare,
            )
            if spare > 0 and backchannel.at_s > ends.get(backchannel.seat, 0.0) + OWN_PAUSE_SECONDS:
                placed.append(backchannel)
                ends[backchannel.seat] = backchannel.end_s
    return placed


def _overlap(placed: list[_Placed], clip_seconds: float) -> float:
    steps = OVERLAP_STEPS_A_SECOND
    talking = np.zeros(round(clip_seconds * steps) + 1, dtype=int)
    for one in placed:
        talking[round(one.at_s * steps) : round(one.end_s * steps)] += 1
    speaking = int((talking >= 1).sum())
    return int((talking >= 2).sum()) / speaking if speaking else 0.0


def _track(samples: int, turns: list[tuple[Turn, float]], person: SourcePerson, level: float) -> np.ndarray:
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


def _table(room_size: list[float], people: int) -> tuple[float, float, float, float]:
    half_length = max(TABLE_HALF_LENGTH_LEAST, TABLE_HALF_LENGTH_A_PAIR * np.ceil(people / 2))
    return room_size[0] / 2, room_size[1] / 2, half_length, TABLE_HALF_WIDTH


def _seats(
    rng: np.random.Generator,
    room_size: list[float],
    people: int,
    far: set[int],
    phone_spots: list[list[float]],
    far_metres: Span,
) -> list[list[float]]:
    x, y, half_length, half_width = _table(room_size, people)
    out_length, out_width = half_length + SEAT_DISTANCE, half_width + SEAT_DISTANCE
    perimeter = 4 * (out_length + out_width)
    start = rng.uniform(0, perimeter)
    at_the_table = [seat for seat in range(people) if seat not in far]
    heads: dict[int, list[float]] = {}
    for place, seat in enumerate(rng.permutation(at_the_table)):
        along = (start + place * perimeter / len(at_the_table) + rng.uniform(-SEAT_STRAY, SEAT_STRAY)) % perimeter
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
    spots = [
        spot
        for spot in _spots(rng, room_size, FAR_SEAT_FROM_A_WALL, HEAD_HEIGHT)
        if abs(spot[0] - x) > out_length or abs(spot[1] - y) > out_width
    ]
    for seat in sorted(far):
        wanted = rng.uniform(*far_metres)
        open_spots = [spot for spot in spots if all(_distance(spot, head) > BETWEEN_HEADS for head in heads.values())]
        heads[seat] = min(
            open_spots, key=lambda spot: abs(min(_distance(spot, phone) for phone in phone_spots) - wanted)
        )
    return [heads[seat] for seat in range(people)]


def _on_the_table(rng: np.random.Generator, room_size: list[float], people: int, phones: int) -> list[list[float]]:
    x, y, half_length, half_width = _table(room_size, people)
    return [
        [
            x + rng.uniform(-1, 1) * (half_length - PHONE_FROM_THE_EDGE),
            y + rng.uniform(-1, 1) * (half_width - PHONE_FROM_THE_EDGE),
            TABLE_HEIGHT + PHONE_MIC_HEIGHT,
        ]
        for _ in range(phones)
    ]


def _by_a_wall(rng: np.random.Generator, room_size: list[float]) -> list[float]:
    spot = [
        rng.uniform(OUT_FROM_A_WALL, room_size[0] - OUT_FROM_A_WALL),
        rng.uniform(OUT_FROM_A_WALL, room_size[1] - OUT_FROM_A_WALL),
        rng.uniform(*BY_A_WALL_HEIGHT),
    ]
    wall = int(rng.integers(2))
    spot[wall] = OUT_FROM_A_WALL if rng.random() < EITHER_WALL_SHARE else room_size[wall] - OUT_FROM_A_WALL
    return spot


def _spots(rng: np.random.Generator, room_size: list[float], margin: float, height: float) -> list[list[float]]:
    return [
        [rng.uniform(margin, room_size[0] - margin), rng.uniform(margin, room_size[1] - margin), height]
        for _ in range(SPOTS_TRIED)
    ]


def _distance(one: list[float], other: list[float]) -> float:
    return float(np.linalg.norm(np.subtract(one, other)))


def _other_sounds(
    rng: np.random.Generator,
    recipe: Recipe,
    pool: list[SourcePerson],
    seated: list[SourcePerson],
    room_size: list[float],
    samples: int,
) -> tuple[list[tuple[list[float], np.ndarray]], list[float], list[OtherTable], Door]:
    hum_spot, hum = _room_hum(rng, recipe, room_size, samples)
    tables = _other_tables(rng, recipe, pool, seated, room_size, samples)
    door_spot, door, door_at = _the_door(rng, recipe, room_size, samples)
    sounds = [(hum_spot, hum), *((spot, chatter) for spot, chatter, _ in tables), (door_spot, door)]
    return (
        sounds,
        [round(v, 3) for v in hum_spot],
        [table_layout for _, _, table_layout in tables],
        Door([round(v, 3) for v in door_spot], [round(float(at), 3) for at in door_at]),
    )


def _room_hum(
    rng: np.random.Generator, recipe: Recipe, room_size: list[float], samples: int
) -> tuple[list[float], np.ndarray]:
    spot = _by_a_wall(rng, room_size)
    level = TALKING_LEVEL * _gain(rng.uniform(*recipe.room_noise_db))
    time = np.arange(samples) / SOURCE_RATE
    mains = float(rng.choice(MAINS_HERTZ))
    hum = sum(
        np.sin(2 * np.pi * mains * harmonic * time + rng.uniform(0, 2 * np.pi)) / harmonic for harmonic in HUM_HARMONICS
    )
    rumble = lfilter([RUMBLE_KEEPS], [1, -RUMBLE_HOLDS], rng.normal(size=samples))
    sound = np.asarray(hum) * MAINS_SHARE + rumble / max(float(np.std(rumble)), NEAR_SILENCE)
    return spot, sound * (level / float(np.sqrt(np.mean(sound**2))))


def _other_tables(
    rng: np.random.Generator,
    recipe: Recipe,
    pool: list[SourcePerson],
    seated: list[SourcePerson],
    room_size: list[float],
    samples: int,
) -> list[tuple[list[float], np.ndarray, OtherTable]]:
    x, y, half_length, half_width = _table(room_size, len(seated))
    at_the_table = {person.person for person in seated}
    unseated_meetings = sorted(
        {person.meeting for person in pool} - {person.meeting for person in pool if person.person in at_the_table}
    )
    tables = _count(rng, recipe.other_tables)
    assert len(unseated_meetings) >= tables, "the Source meetings hold too few people for another table's chatter"
    spots: list[list[float]] = []
    for spot in _spots(rng, room_size, OTHER_TABLE_FROM_A_WALL, HEAD_HEIGHT):
        far_enough = (
            abs(spot[0] - x) > half_length + AWAY_FROM_THE_TABLE or abs(spot[1] - y) > half_width + AWAY_FROM_THE_TABLE
        )
        if len(spots) < tables and far_enough and all(_distance(spot, other) > BETWEEN_TABLES for other in spots):
            spots.append(spot)
    assert len(spots) == tables, "the room is too small for its other tables"
    return [
        (spot, *_another_table(rng, recipe, [person for person in pool if person.meeting == meeting], samples, spot))
        for meeting, spot in zip(rng.choice(unseated_meetings, tables, replace=False), spots, strict=True)
    ]


def _another_table(
    rng: np.random.Generator, recipe: Recipe, people: list[SourcePerson], samples: int, spot: list[float]
) -> tuple[np.ndarray, OtherTable]:
    length = max(turn.end_s for person in people for turn in person.turns)
    from_s = float(rng.uniform(0, length - recipe.clip_seconds))
    # Each person's own turns, cut tightly, so the others' voices their headset caught aren't heard twice.
    level = TALKING_LEVEL * _gain(rng.uniform(*recipe.other_table_db))
    within = [
        [
            (turn, turn.start_s - from_s)
            for turn in person.turns
            if from_s <= turn.start_s and turn.end_s <= from_s + recipe.clip_seconds
        ]
        for person in people
    ]
    chatter = np.sum(
        [_track(samples, turns, person, level) for person, turns in zip(people, within, strict=True)], axis=0
    )
    laughs = [(person, laugh) for person in people for laugh in person.laughs]
    clatter: list[Clatter] = []
    kind: ClatterKind
    for at in _times(rng, recipe.clatter_per_minute, recipe.clip_seconds):
        if laughs and rng.random() < LAUGH_SHARE:
            person, (start, end) = laughs[int(rng.integers(len(laughs)))]
            sound, kind = np.asarray(person.speech(start, end), dtype=float), "laugh"
        else:
            sound, kind = _cutlery(rng), "cutlery"
        _lay(chatter, sound, at, TALKING_LEVEL * _gain(rng.uniform(*recipe.clatter_db)))
        clatter.append(Clatter(kind, round(float(at), 3)))
    return chatter, OtherTable(people[0].meeting, round(from_s, 3), [round(v, 3) for v in spot], clatter)


def _the_door(
    rng: np.random.Generator, recipe: Recipe, room_size: list[float], samples: int
) -> tuple[list[float], np.ndarray, np.ndarray]:
    spot = _by_a_wall(rng, room_size)
    door = np.zeros(samples)
    door_at = _times(rng, recipe.door_per_minute, recipe.clip_seconds)
    for at in door_at:
        _lay(door, _door_shutting(rng), at, TALKING_LEVEL * _gain(rng.uniform(*recipe.clatter_db)))
    return spot, door, door_at


def _times(rng: np.random.Generator, per_minute: Span, clip_seconds: float) -> np.ndarray:
    expected = float(rng.uniform(*per_minute)) * clip_seconds / 60
    times: np.ndarray = np.sort(rng.uniform(0, clip_seconds, rng.poisson(expected)))
    return times


def _lay(track: np.ndarray, sound: np.ndarray, at_s: float, level: float) -> None:
    begin = round(at_s * SOURCE_RATE)
    piece = (sound * level / float(np.sqrt(np.mean(sound**2))))[: len(track) - begin]
    track[begin : begin + len(piece)] += piece


def _ring(rng: np.random.Generator, seconds: float, hertz: Span, decay_s: Span, modes: int) -> np.ndarray:
    time = np.arange(round(seconds * SOURCE_RATE)) / SOURCE_RATE
    return np.asarray(
        sum(
            np.sin(2 * np.pi * rng.uniform(*hertz) * time + rng.uniform(0, 2 * np.pi))
            * np.exp(-time / rng.uniform(*decay_s))
            for _ in range(modes)
        )
    )


def _cutlery(rng: np.random.Generator) -> np.ndarray:
    clinks = _count(rng, CLINKS)
    gaps = np.concatenate([[0.0], np.cumsum(rng.uniform(*BETWEEN_CLINKS_SECONDS, clinks - 1))])
    sound = np.zeros(round((gaps[-1] + CLINK_SECONDS) * SOURCE_RATE))
    for at in gaps:
        clink = _ring(rng, CLINK_SECONDS, CLINK_HERTZ, CLINK_DECAY_SECONDS, CLINK_TONES) * rng.uniform(*CLINK_STRENGTH)
        sound[round(at * SOURCE_RATE) : round(at * SOURCE_RATE) + len(clink)] += clink
    return sound


def _door_shutting(rng: np.random.Generator) -> np.ndarray:
    click = _ring(rng, LATCH_SECONDS, LATCH_HERTZ, LATCH_DECAY_SECONDS, LATCH_TONES)
    knock = lfilter([KNOCK_KEEPS], [1, -KNOCK_HOLDS], rng.normal(size=round(THUD_SECONDS * SOURCE_RATE))) * np.exp(
        -np.arange(round(THUD_SECONDS * SOURCE_RATE)) / (KNOCK_DECAY_SECONDS * SOURCE_RATE)
    )
    thud = _ring(rng, THUD_SECONDS, THUD_HERTZ, THUD_DECAY_SECONDS, THUD_TONES) + knock / max(
        float(np.abs(knock).max()), NEAR_SILENCE
    )
    return np.concatenate([click * LATCH_LEVEL, np.zeros(round(LATCH_TO_THUD_SECONDS * SOURCE_RATE)), thud])


def _phones(rng: np.random.Generator, recipe: Recipe, heard: np.ndarray) -> list[ComposedPhone]:
    """The first is the reference: on the clip's own clock, from its start (ADR 140)."""
    count = len(heard)
    joins = np.concatenate([[0.0], rng.uniform(0, TAPS_IN_WITHIN_SECONDS, count - 1)])
    if rng.random() < recipe.late_phones_share:
        late = min(_count(rng, recipe.late_phones), count - 1)
        for phone in rng.choice(np.arange(1, count), size=late, replace=False):
            joins[phone] = rng.uniform(*recipe.late_by_clip_share) * recipe.clip_seconds
    offsets = np.concatenate([[0.0], rng.uniform(*recipe.phone_offset_seconds, count - 1)])
    drifts = np.concatenate([[0.0], rng.uniform(*recipe.phone_drift_ppm, count - 1)])
    gapped = int(rng.integers(count)) if rng.random() < recipe.gap_share else -1
    clip_time = np.arange(heard.shape[1]) / PHONE_RATE
    phones = []
    for phone in range(count):
        offset, drift = round(float(offsets[phone]), 6), round(float(drifts[phone]), 3)
        # It taps when the clip reaches its join, whatever its own clock reads then.
        untapped = SimulatedPhone(_silent, PHONE_RATE, clock_offset=offset, drift_ppm=drift)
        on_its_clock = replace(untapped, taps_at_own_clock=round(float(untapped.clock(joins[phone])), 6))
        sent = int(on_its_clock.heard_at(np.array([recipe.clip_seconds]))[0])
        audio = np.interp(on_its_clock.moments_of(np.arange(sent)), clip_time, heard[phone])
        audio += rng.normal(0, _gain(rng.uniform(*recipe.phone_hiss_dbfs)), sent)
        missing: tuple[Span, ...] = ()
        if phone == gapped:
            length = rng.uniform(*recipe.gap_seconds)
            begin = rng.uniform(0, max(0.0, sent / PHONE_RATE - length))
            missing = ((round(begin, 3), round(begin + length, 3)),)
            audio[round(missing[0][0] * PHONE_RATE) : round(missing[0][1] * PHONE_RATE)] = 0
        recorded = np.clip(np.round(audio * 32767), -32768, 32767).astype(np.int16)
        phones.append((recorded, replace(on_its_clock, hears=partial(_recorded, recorded), missing=missing)))
    # Each Phone's seed for its timing checks' draws, drawn after everything else, so it moves no sound.
    seeds = rng.integers(2**32, size=count)
    return [
        ComposedPhone(
            audio,
            replace(simulated, round_trips=recipe.timing_check_round_trip_seconds, seed=int(seeds[phone])),
        )
        for phone, (audio, simulated) in enumerate(phones)
    ]


def _silent(first: int, moments: np.ndarray) -> np.ndarray:
    return np.zeros(0, dtype=np.int16)


def _recorded(audio: np.ndarray, first: int, moments: np.ndarray) -> np.ndarray:
    return audio[first : first + len(moments)]


def _gain(db: float) -> float:
    return float(10 ** (db / 20))
