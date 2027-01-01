from collections import defaultdict

import pytest

from voicewell.test_session.played_orders import PlayedTaps
from voicewell.test_session.searched import seeds


@pytest.mark.parametrize("seed", seeds(50, nightly=1000))
def test_each_recording_keeps_the_sound_from_its_tap_to_the_phones_next(seed: int) -> None:
    played = PlayedTaps(seed)

    played.plays()

    numbers = defaultdict[str, list[int | None]](list)
    for tap in played.tapped:
        numbers[tap.phone if tap.was_let_in else "a stranger"].append(tap.number)
    assert set(numbers.pop("a stranger", [])) <= {None}
    assert numbers
    for counted in numbers.values():
        assert counted == [*range(1, len(counted) + 1)]
    assert any(came.is_whole for came in played.sound)
    for came in played.sound:
        end = came.before_the_next_tap
        assert came.kept == [sample for sample in came.samples if end is None or sample < end], came
        assert came.is_whole == (end is not None and came.samples.stop >= end), came
