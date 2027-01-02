import asyncio
from collections.abc import Iterator
from typing import Literal

from searched import met_in, seeds

from voicewell.test_session.played_orders import NoisyEvening

type _Stage = Literal["live", "settled", "gone"]


def test_every_phrase_told_of_comes_to_an_end_however_phones_come_and_go_and_the_diarizer_errs() -> None:
    assert met_in(seeds(8, nightly=100), _tells_each_phrase_to_its_end) == {
        ("live", "settled"),
        ("live", "gone"),
        ("gone", "settled"),
    }


def _tells_each_phrase_to_its_end(seed: int) -> Iterator[tuple[_Stage, _Stage]]:
    evening = NoisyEvening(seed)
    asyncio.run(evening.plays())
    assert evening.all_heard
    assert any("settled" in told for told in evening.told.values())
    for told in evening.told.values():
        assert told[-1] != "live", told
        assert "settled" not in told[:-1], told
        if told[0] != told[-1]:
            yield told[0], told[-1]
