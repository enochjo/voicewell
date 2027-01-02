from collections import defaultdict
from collections.abc import Iterator
from typing import Literal

from searched import met_in, seeds

from voicewell.test_session.played_orders import PlayedTaps

type _Tapping = Literal[
    "a stranger taps",
    "sound comes before the next tap",
    "a tap comes within the sound",
    "sound comes late, after the next tap",
]


def test_each_recording_keeps_the_sound_from_its_tap_to_the_phones_next() -> None:
    assert met_in(seeds(50, nightly=1000), _keeps_each_recordings_own_sound) == {
        "a stranger taps",
        "sound comes before the next tap",
        "a tap comes within the sound",
        "sound comes late, after the next tap",
    }


def _keeps_each_recordings_own_sound(seed: int) -> Iterator[_Tapping]:
    played = PlayedTaps(seed)
    played.plays()
    numbers = defaultdict[str, list[int | None]](list)
    for tap in played.tapped:
        numbers[tap.phone if tap.was_let_in else "a stranger"].append(tap.number)
    strangers = numbers.pop("a stranger", [])
    assert set(strangers) <= {None}
    if strangers:
        yield "a stranger taps"
    assert numbers
    for counted in numbers.values():
        assert counted == [*range(1, len(counted) + 1)]
    assert any(came.is_whole for came in played.sound)
    for came in played.sound:
        end = came.before_the_next_tap
        assert came.kept == [sample for sample in came.samples if end is None or sample < end], came
        assert came.is_whole == (end is not None and came.samples.stop >= end), came
        if end is None:
            yield "sound comes before the next tap"
        elif end < came.samples.start:
            yield "sound comes late, after the next tap"
        elif end in came.samples[1:]:
            yield "a tap comes within the sound"
