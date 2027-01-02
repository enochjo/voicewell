import asyncio

from searched import played_with, seeds

from voicewell.test_session.played_orders import NoisyEvening


def test_every_phrase_told_of_comes_to_an_end_however_phones_come_and_go_and_the_diarizer_errs() -> None:
    met = set[str]()

    for seed in seeds(8, nightly=100):
        evening = NoisyEvening(seed)
        with played_with(seed):
            asyncio.run(evening.plays())
            assert evening.all_heard
            assert any("settled" in told for told in evening.told.values())
            for told in evening.told.values():
                assert told[-1] != "live", told
                assert "settled" not in told[:-1], told
        met.update(f"{told[0]}, then {told[-1]}" for told in evening.told.values() if told[0] != told[-1])

    assert met == {"live, then settled", "live, then gone", "gone, then settled"}
