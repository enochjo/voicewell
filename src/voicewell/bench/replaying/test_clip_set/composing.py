"""Composing one Test clip from its recipe and seed (ADRs 63, 64, 65): real turns dealt to a table of people in a
simulated room, heard by raw simulated Phones on their own made-up clocks."""

from collections import Counter
from dataclasses import dataclass
from typing import Any

import numpy as np
import pyroomacoustics as pra
from scipy.signal import lfilter, resample_poly

from voicewell.bench.replaying.test_clip_set.definitions import (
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
# The longest turn, in seconds, that counts as a line for someone who says only a line or two.
LINE_SECONDS = 6.0
# How far another table's chatter is from the table's edge, and from another table's, at the least, in metres.
AWAY_FROM_THE_TABLE = 1.5
BETWEEN_TABLES = 2.0
# The share of another table's clatter that is someone there laughing; the rest is their cutlery.
LAUGH_SHARE = 0.4
# How many random spots in the room are tried when one must be found far from something, such as every Phone.
SPOTS_TRIED = 400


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
    quiet = _some_seats(rng, len(seated), recipe.quiet_talkers)
    levels_db = [
        float(rng.uniform(*recipe.talker_level_db))
        + (float(rng.uniform(*recipe.quiet_talker_db)) if seat in quiet else 0)
        for seat in range(len(seated))
    ]
    for seat, person in enumerate(seated):
        track = [(turn, at) for who, turn, at in placed if who == seat]
        room.add_source(seats[seat], signal=_track(samples, track, person, TALKING_LEVEL * _gain(levels_db[seat])))
    sounds, sounds_layout = _other_sounds(rng, recipe, pool, seated, room_size, samples)
    for spot, sound in sounds:
        room.add_source(spot, signal=sound)
    room.add_microphone_array(np.array(phone_spots).T)
    room.simulate()
    heard = resample_poly(room.mic_array.signals[:, :samples], PHONE_RATE // SOURCE_RATE, 1, axis=1)
    sensitivity = np.array([_gain(db) for db in rng.uniform(*recipe.phone_sensitivity_db, size=len(phone_spots))])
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
            {
                "person": person.person,
                "meeting": person.meeting,
                "seat": [round(x, 3) for x in seats[seat]],
                "nearest_phone_metres": round(min(_distance(seats[seat], spot) for spot in phone_spots), 3),
                "level_db": round(levels_db[seat], 2),
                "says_a_line_or_two": seat in few_lines,
            }
            for seat, person in enumerate(seated)
        ],
        "phones": [[round(x, 3) for x in spot] for spot in phone_spots],
        **sounds_layout,
        "overlap_share": round(_overlap(placed, recipe.clip_seconds), 3),
        "turns": [
            {"person": seated[seat].person, "from_s": turn.start_s, "to_s": turn.end_s, "at_s": round(at, 3)}
            for seat, turn, at in sorted(placed, key=lambda one: one[2])
        ],
    }
    return ComposedClip(phones, answer_key, layout)


def _count(rng: np.random.Generator, between: tuple[int, int]) -> int:
    """A whole number from `between`'s low to its high, both included."""
    return int(rng.integers(between[0], between[1] + 1))


def _some_seats(rng: np.random.Generator, people: int, between: tuple[int, int]) -> set[int]:
    """A number of different seats drawn from `between`, out of `people`."""
    return {int(seat) for seat in rng.choice(people, _count(rng, between), replace=False)}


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
    rng: np.random.Generator, recipe: Recipe, seated: list[SourcePerson], few_lines: set[int], gaps: np.ndarray
) -> list[tuple[int, Turn, float]]:
    """Deals whole turns among the seated people, with uneven shares, and places them in clip time with their pauses
    pushed toward the clip's level of talking over each other (ADR 64). The people in `few_lines` get one or two
    short turns each, dealt early enough to fit. Each is (seat, turn, clip second it starts)."""
    shares = rng.dirichlet(np.ones(len(seated)))
    turns_left = [
        [
            turn
            for turn in person.turns
            if not _is_reply(turn) and turn.end_s - turn.start_s <= recipe.longest_turn_seconds
        ]
        for person in seated
    ]
    replies_left = [[turn for turn in person.turns if _is_reply(turn)] for person in seated]
    for left in turns_left + replies_left:
        rng.shuffle(left)
    dealt: list[_Dealt] = []
    dealt_seconds = 0.0
    previous = -1
    while dealt_seconds < 2 * recipe.clip_seconds:
        free = [seat for seat in range(len(seated)) if seat not in (previous, *few_lines) and turns_left[seat]]
        if not free:
            break
        weights = shares[free] / shares[free].sum()
        seat = free[int(rng.choice(len(free), p=weights))]
        turn = turns_left[seat].pop()
        reply = None
        if turn.end_s - turn.start_s >= 3 and rng.random() < recipe.backchannel_share:
            repliers = [
                other for other in range(len(seated)) if other not in (seat, *few_lines) and replies_left[other]
            ]
            if repliers:
                other = repliers[int(rng.integers(len(repliers)))]
                reply = (other, replies_left[other].pop(), float(rng.random()))
        dealt.append(_Dealt(seat, turn, float(rng.choice(gaps)), reply))
        dealt_seconds += turn.end_s - turn.start_s
        previous = seat
    for seat in sorted(few_lines):
        lines = sorted(turns_left[seat], key=lambda turn: turn.end_s - turn.start_s)
        lines = [turn for turn in lines if turn.end_s - turn.start_s <= LINE_SECONDS] or lines[:1]
        for index in rng.choice(len(lines), min(_count(rng, (1, 2)), len(lines)), replace=False):
            fits = np.cumsum([one.turn.end_s - one.turn.start_s for one in dealt]) < 0.7 * recipe.clip_seconds
            where = int(rng.integers(1, max(2, int(fits.sum()))))
            dealt.insert(where, _Dealt(seat, lines[index], float(rng.choice(gaps)), None))
    target = rng.uniform(*recipe.overlap_share)
    # Pushes up to 8 s reach Talking over each other's 30 to 40% on the Source meetings, where 3 s reached 24%.
    candidates = [_place(dealt, push, recipe.clip_seconds) for push in np.linspace(-3.0, 8.0, 111)]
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


def _seats(
    rng: np.random.Generator,
    room_size: list[float],
    people: int,
    far: set[int],
    phone_spots: list[list[float]],
    far_metres: Span,
) -> list[list[float]]:
    """Each person's head: spread evenly around the table's edge in a random order, but for those in `far`, who sit
    back from the table where their nearest Phone is as near as can be found to a distance drawn from `far_metres`."""
    x, y, half_length, half_width = _table(room_size, people)
    out_length, out_width = half_length + SEAT_DISTANCE, half_width + SEAT_DISTANCE
    perimeter = 4 * (out_length + out_width)
    start = rng.uniform(0, perimeter)
    at_the_table = [seat for seat in range(people) if seat not in far]
    heads: dict[int, list[float]] = {}
    for place, seat in enumerate(rng.permutation(at_the_table)):
        along = (start + place * perimeter / len(at_the_table) + rng.uniform(-0.1, 0.1)) % perimeter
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
        for spot in _spots(rng, room_size, 0.4, HEAD_HEIGHT)
        if abs(spot[0] - x) > out_length or abs(spot[1] - y) > out_width
    ]
    for seat in sorted(far):
        wanted = rng.uniform(*far_metres)
        open_spots = [spot for spot in spots if all(_distance(spot, head) > 0.6 for head in heads.values())]
        heads[seat] = min(
            open_spots, key=lambda spot: abs(min(_distance(spot, phone) for phone in phone_spots) - wanted)
        )
    return [heads[seat] for seat in range(people)]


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


def _spots(rng: np.random.Generator, room_size: list[float], margin: float, height: float) -> list[list[float]]:
    """SPOTS_TRIED random spots at `height`, each at least `margin` metres from every wall."""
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
) -> tuple[list[tuple[list[float], np.ndarray]], dict[str, Any]]:
    """Every sound in the room but the table's talk, each at its own spot (ADR 64): the faint hum; other tables, each a
    stretch of a Source meeting none of the table's people sat in, with its cutlery and laughter; and the door. Also
    where each was, for the clip's layout."""
    sounds = []
    hum_spot = _by_a_wall(rng, room_size)
    sounds.append((hum_spot, _hum(rng, samples, TALKING_LEVEL * _gain(rng.uniform(*recipe.room_noise_db)))))

    x, y, half_length, half_width = _table(room_size, len(seated))
    at_the_table = {person.person for person in seated}
    unseated_meetings = sorted(
        {person.meeting for person in pool} - {person.meeting for person in pool if person.person in at_the_table}
    )
    tables = _count(rng, recipe.other_tables)
    assert len(unseated_meetings) >= tables, "the Source meetings hold too few people for another table's chatter"
    spots: list[list[float]] = []
    for spot in _spots(rng, room_size, 0.8, HEAD_HEIGHT):
        far_enough = (
            abs(spot[0] - x) > half_length + AWAY_FROM_THE_TABLE or abs(spot[1] - y) > half_width + AWAY_FROM_THE_TABLE
        )
        if len(spots) < tables and far_enough and all(_distance(spot, other) > BETWEEN_TABLES for other in spots):
            spots.append(spot)
    assert len(spots) == tables, "the room is too small for its other tables"
    other_tables = []
    for meeting, spot in zip(rng.choice(unseated_meetings, tables, replace=False), spots, strict=True):
        people = [person for person in pool if person.meeting == meeting]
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
        clatter = []
        for at in np.sort(
            rng.uniform(
                0, recipe.clip_seconds, rng.poisson(_per_clip(rng, recipe.clatter_per_minute, recipe.clip_seconds))
            )
        ):
            if laughs and rng.random() < LAUGH_SHARE:
                person, (start, end) = laughs[int(rng.integers(len(laughs)))]
                sound, kind = np.asarray(person.speech(start, end), dtype=float), "laugh"
            else:
                sound, kind = _cutlery(rng), "cutlery"
            _lay(chatter, sound, at, TALKING_LEVEL * _gain(rng.uniform(*recipe.clatter_db)))
            clatter.append({"kind": kind, "at_s": round(float(at), 3)})
        sounds.append((spot, chatter))
        other_tables.append(
            {
                "meeting": str(meeting),
                "from_s": round(from_s, 3),
                "spot": [round(v, 3) for v in spot],
                "clatter": clatter,
            }
        )

    door_spot = _by_a_wall(rng, room_size)
    door = np.zeros(samples)
    door_at = np.sort(
        rng.uniform(0, recipe.clip_seconds, rng.poisson(_per_clip(rng, recipe.door_per_minute, recipe.clip_seconds)))
    )
    for at in door_at:
        _lay(door, _door(rng), at, TALKING_LEVEL * _gain(rng.uniform(*recipe.clatter_db)))
    sounds.append((door_spot, door))
    layout = {
        "hum": [round(v, 3) for v in hum_spot],
        "other_tables": other_tables,
        "door": {"spot": [round(v, 3) for v in door_spot], "at_s": [round(float(at), 3) for at in door_at]},
    }
    return sounds, layout


def _per_clip(rng: np.random.Generator, per_minute: Span, clip_seconds: float) -> float:
    """How many times a sound is expected in a clip `clip_seconds` long, at a rate a minute drawn from `per_minute`."""
    return float(rng.uniform(*per_minute)) * clip_seconds / 60


def _lay(track: np.ndarray, sound: np.ndarray, at_s: float, level: float) -> None:
    """Adds `sound` to `track` from `at_s`, at `level` RMS over its own length, cut at the track's end."""
    begin = round(at_s * SOURCE_RATE)
    piece = (sound * level / float(np.sqrt(np.mean(sound**2))))[: len(track) - begin]
    track[begin : begin + len(piece)] += piece


def _ring(rng: np.random.Generator, seconds: float, hertz: Span, decay_s: Span, modes: int) -> np.ndarray:
    """A struck thing ringing: `modes` tones from `hertz`, each dying away over a time from `decay_s`."""
    time = np.arange(round(seconds * SOURCE_RATE)) / SOURCE_RATE
    return np.asarray(
        sum(
            np.sin(2 * np.pi * rng.uniform(*hertz) * time + rng.uniform(0, 2 * np.pi))
            * np.exp(-time / rng.uniform(*decay_s))
            for _ in range(modes)
        )
    )


def _cutlery(rng: np.random.Generator) -> np.ndarray:
    """A fork or knife against a plate or glass: one to four clinks, close together."""
    clinks = _count(rng, (1, 4))
    gaps = np.concatenate([[0.0], np.cumsum(rng.uniform(0.08, 0.4, clinks - 1))])
    sound = np.zeros(round((gaps[-1] + 0.3) * SOURCE_RATE))
    for at in gaps:
        clink = _ring(rng, 0.3, (1500.0, 6500.0), (0.02, 0.08), 4) * rng.uniform(0.4, 1.0)
        sound[round(at * SOURCE_RATE) : round(at * SOURCE_RATE) + len(clink)] += clink
    return sound


def _door(rng: np.random.Generator) -> np.ndarray:
    """A door shutting: its latch clicks, then it thuds into its frame."""
    click = _ring(rng, 0.05, (2000.0, 3500.0), (0.005, 0.01), 2)
    knock = lfilter([0.05], [1, -0.95], rng.normal(size=round(0.25 * SOURCE_RATE))) * np.exp(
        -np.arange(round(0.25 * SOURCE_RATE)) / (0.05 * SOURCE_RATE)
    )
    thud = _ring(rng, 0.25, (60.0, 120.0), (0.04, 0.08), 2) + knock / max(float(np.abs(knock).max()), 1e-9)
    return np.concatenate([click * 0.3, np.zeros(round(0.03 * SOURCE_RATE)), thud])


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
