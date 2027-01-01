import asyncio

import pytest

from voicewell.test_session.played_orders import NoisyEvening
from voicewell.test_session.searched import seeds


@pytest.mark.parametrize("seed", seeds(8, nightly=100))
def test_every_phrase_told_of_comes_to_an_end_however_phones_come_and_go_and_the_diarizer_errs(seed: int) -> None:
    evening = NoisyEvening(seed)

    asyncio.run(evening.plays())

    assert evening.all_heard
    assert any("settled" in told for told in evening.told.values())
    for told in evening.told.values():
        assert told[-1] != "live", told
        assert "settled" not in told[:-1], told
