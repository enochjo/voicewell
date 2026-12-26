from voicewell.front_desk.trials import played

_FEWEST_GPUS_RENTED = 21


def test_no_gpu_and_no_cent_goes_astray_on_evenings_when_much_goes_wrong() -> None:
    evenings = [played(number) for number in range(1, 31)]

    assert [(evening.number, fault) for evening in evenings for fault in evening.faults] == []
    assert sum(evening.gpus_rented for evening in evenings) >= _FEWEST_GPUS_RENTED
