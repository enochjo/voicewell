from collections import defaultdict

from searched import played_with, seeds

from voicewell.test_session.played_orders import PlayedTaps


def test_each_recording_keeps_the_sound_from_its_tap_to_the_phones_next() -> None:
    met = set[str]()

    for seed in seeds(50, nightly=1000):
        played = PlayedTaps(seed)
        played.plays()
        with played_with(seed):
            _keeps_each_recordings_own_sound(played)
        met |= {"a stranger taps" for tap in played.tapped if not tap.was_let_in}
        ends = [(came.samples, came.before_the_next_tap) for came in played.sound]
        met |= {"sound comes before the next tap" for _, end in ends if end is None}
        met |= {"a tap comes within the sound" for samples, end in ends if end in samples[1:]}
        met |= {
            "sound comes late, after the next tap" for samples, end in ends if end is not None and end < samples.start
        }

    assert met == {
        "a stranger taps",
        "sound comes before the next tap",
        "a tap comes within the sound",
        "sound comes late, after the next tap",
    }


def _keeps_each_recordings_own_sound(played: PlayedTaps) -> None:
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
