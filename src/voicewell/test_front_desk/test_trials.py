from voicewell.front_desk.trials import played


def test_no_gpu_and_no_cent_goes_astray_on_evenings_when_much_goes_wrong() -> None:
    evenings = [played(number) for number in range(1, 31)]

    assert [(number, fault) for number, _, faults, _ in evenings for fault in faults] == []
    assert sum(rented for _, rented, _, _ in evenings) > 20
