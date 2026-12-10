"""The Front desk, from the outside: its web interface, and scripts/gpus, which sees and ends what Renting rents, with
RunPod, a session's GPU and the clock faked."""

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from httpx2 import Response
from starlette.testclient import TestClient

from voicewell.clock.stepped import SteppedClock
from voicewell.phone_link import (
    DEPLOY_GATE,
    OWNER_PASS_HEADER,
    DeployGateAnswer,
    START_SESSION,
    NoSessionLiveOrStarting,
    SessionLiveOrStarting,
    StartFailed,
    WayIn,
)
from voicewell.renting import (
    HOST_PASS_ASK,
    SESSION,
    BenchJob,
    Card,
    GpuState,
    HostPassAnswer,
    Renting,
    Sessions,
    gpus_command,
)
from voicewell.renting.runpod.fake import FakeRunPod
from voicewell.renting.session_gpus.fake import FakeSessionGpus
from voicewell.startups import gpus
from voicewell.startups.front_desk import front_desk, main

RTX_2000_ADA = Card("NVIDIA RTX 2000 Ada Generation", Decimal("0.24"), 16, "NVIDIA")
A4000 = Card("NVIDIA RTX A4000", Decimal("0.25"), 16, "NVIDIA")
A4500 = Card("NVIDIA RTX A4500", Decimal("0.26"), 20, "NVIDIA")
L4 = Card("NVIDIA L4", Decimal("0.43"), 24, "NVIDIA")
RTX_5090 = Card("NVIDIA GeForce RTX 5090", Decimal("1.40"), 32, "NVIDIA")
OWNER_PASS = "owner-pass-1"
# When RunPod is to stop a GPU rented straight on the fake, far past any test's clock, so it keeps running.
A_YEAR_ON = datetime(2027, 1, 1, tzinfo=UTC)


def a_front_desk(runpod: FakeRunPod, phone_page_files: Path, *, host_pass: str | None = None) -> TestClient:
    """The Front desk renting from `runpod` and showing the Phone page in `phone_page_files`. Its sessions' GPUs answer
    the Host pass ask with `host_pass`, or never when it is None."""
    gpus = FakeSessionGpus(runpod, "https://session.voicewell.test")
    if host_pass is not None:
        gpus.answer(HOST_PASS_ASK, HostPassAnswer(host_pass))
    # As the Front desk's startup builds it: today's build of hearing needs 16 GB.
    renting = Renting(runpod, runpod.clock, Sessions(gpus, 16))
    return TestClient(front_desk(renting, phone_page_files, OWNER_PASS))


def start_a_session(desk: TestClient, owner_pass: str | None = OWNER_PASS) -> Response:
    """The Front desk's response to starting a session, carrying `owner_pass`, or none when it is None."""
    headers = {} if owner_pass is None else {OWNER_PASS_HEADER: owner_pass}
    return desk.request(START_SESSION.method, START_SESSION.path, headers=headers)


class TestStartingASession:
    @pytest.mark.parametrize(
        "catalog",
        [[L4, A4500, A4000, RTX_2000_ADA], [RTX_2000_ADA, A4000, A4500, L4]],
        ids=["dearest first", "cheapest first"],
    )
    def test_a_session_starts_on_the_cheapest_free_card_that_meets_the_card_rule_whatever_order_the_catalog_lists_them(
        self, tmp_path: Path, catalog: list[Card]
    ) -> None:
        runpod = FakeRunPod(catalog, SteppedClock())
        runpod.has_free(RTX_2000_ADA, 0)
        desk = a_front_desk(runpod, tmp_path, host_pass="host-pass-1")

        response = start_a_session(desk)

        assert START_SESSION.read(response.text) == WayIn("https://session.voicewell.test", "host-pass-1")
        assert list(runpod.running.values()) == [A4000]

    @pytest.mark.parametrize(
        ("price", "rented"), [(Decimal("1.00"), True), (Decimal("1.0001"), False)], ids=["at it", "just over it"]
    )
    def test_the_price_limit_is_inclusive_a_card_at_exactly_1_dollar_an_hour_is_rented_and_one_just_over_is_not(
        self, tmp_path: Path, price: Decimal, rented: bool
    ) -> None:
        # A Card's price includes its disk.
        card = Card("NVIDIA RTX PRO 5000 Blackwell", price, 48, "NVIDIA")
        runpod = FakeRunPod([card], SteppedClock())
        desk = a_front_desk(runpod, tmp_path, host_pass="host-pass-1")

        start_a_session(desk)

        assert list(runpod.running.values()) == ([card] if rented else [])

    def test_a_card_with_less_memory_than_todays_build_needs_is_never_rented(self, tmp_path: Path) -> None:
        # Today's build of hearing needs 16 GB.
        too_small = Card("NVIDIA RTX A2000", Decimal("0.10"), 15, "NVIDIA")
        runpod = FakeRunPod([too_small, A4000], SteppedClock())
        desk = a_front_desk(runpod, tmp_path, host_pass="host-pass-1")

        start_a_session(desk)

        assert list(runpod.running.values()) == [A4000]

    def test_a_card_not_made_by_nvidia_is_never_rented(self, tmp_path: Path) -> None:
        amd = Card("AMD Instinct MI300X OAM", Decimal("0.10"), 192, "AMD")
        runpod = FakeRunPod([amd, A4000], SteppedClock())
        desk = a_front_desk(runpod, tmp_path, host_pass="host-pass-1")

        start_a_session(desk)

        assert list(runpod.running.values()) == [A4000]

    def test_when_no_card_that_meets_the_card_rule_is_free_the_session_does_not_start_and_no_gpu_is_left_running(
        self, tmp_path: Path
    ) -> None:
        # The RTX 5090, over the price limit, is free, and still never rented.
        runpod = FakeRunPod([RTX_2000_ADA, A4000, RTX_5090], SteppedClock())
        runpod.has_free(RTX_2000_ADA, 0)
        runpod.has_free(A4000, 0)
        desk = a_front_desk(runpod, tmp_path, host_pass="host-pass-1")

        response = start_a_session(desk)

        assert START_SESSION.read(response.text) == StartFailed("No GPU is free right now.")
        assert runpod.running == {}
        assert runpod.ended == {}

    @pytest.mark.parametrize("owner_pass", [None, "", "owner-pass-2", OWNER_PASS + "x"])
    def test_a_start_without_the_owner_pass_is_refused_and_rents_no_gpu(
        self, tmp_path: Path, owner_pass: str | None
    ) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())
        desk = a_front_desk(runpod, tmp_path, host_pass="host-pass-1")

        response = start_a_session(desk, owner_pass)

        assert response.status_code == 401
        assert runpod.running == {}
        assert runpod.ended == {}


def ask_the_deploy_gate(desk: TestClient) -> DeployGateAnswer:
    """The Front desk's answer to the deploy gate, read as its definition reads it."""
    return DEPLOY_GATE.read(desk.request(DEPLOY_GATE.method, DEPLOY_GATE.path).text)


class TestWaitingToDeploy:
    def test_the_front_desk_says_a_session_is_live_until_its_gpu_is_ended(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())
        desk = a_front_desk(runpod, tmp_path, host_pass="host-pass-1")

        before = ask_the_deploy_gate(desk)
        start_a_session(desk)
        during = ask_the_deploy_gate(desk)
        asyncio.run(runpod.end("gpu-1"))
        after = ask_the_deploy_gate(desk)

        assert before == NoSessionLiveOrStarting()
        assert during == SessionLiveOrStarting()
        assert after == NoSessionLiveOrStarting()

    def test_runpod_stops_a_sessions_gpu_once_the_longest_run_has_passed_since_it_was_rented_and_it_is_no_longer_live(
        self, tmp_path: Path
    ) -> None:
        clock = SteppedClock()
        runpod = FakeRunPod([A4000], clock)
        desk = a_front_desk(runpod, tmp_path, host_pass="host-pass-1")
        asyncio.run(clock.step(5 * 60))

        start_a_session(desk)
        # The setting, 2 hours.
        asyncio.run(clock.step((timedelta(hours=2) - timedelta(seconds=1)).total_seconds()))
        just_before = ask_the_deploy_gate(desk)
        asyncio.run(clock.step(1))
        at_it = ask_the_deploy_gate(desk)

        assert just_before == SessionLiveOrStarting()
        assert at_it == NoSessionLiveOrStarting()
        assert [gpu.state for gpu in asyncio.run(runpod.rented())] == [GpuState.STOPPED]

    def test_a_sessions_gpu_is_not_deleted_when_its_program_ends(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())
        desk = a_front_desk(runpod, tmp_path, host_pass="host-pass-1")
        start_a_session(desk)

        runpod.exits("gpu-1")

        assert (runpod.running, runpod.ended) == ({"gpu-1": A4000}, {})

    def test_the_accounts_other_gpus_bench_jobs_gpus_and_a_stopped_sessions_gpu_are_never_taken_for_a_live_session(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())
        desk = a_front_desk(runpod, tmp_path)
        stopped = asyncio.run(runpod.rent(A4000, SESSION, A_YEAR_ON))
        assert stopped is not None
        runpod.has_state(stopped, GpuState.STOPPED)
        asyncio.run(runpod.rent(A4000, BenchJob("remake1"), A_YEAR_ON))
        # Named as a Bench run named its GPU before Bench jobs had names.
        runpod.rented_outside(A4000, "voicewell-bench")
        # Rented on the account outside the app.
        runpod.rented_outside(A4000, "my-notebook")

        assert ask_the_deploy_gate(desk) == NoSessionLiveOrStarting()


class TestThePhonePage:
    def test_opening_the_front_desks_address_shows_the_phone_page(self, tmp_path: Path) -> None:
        (tmp_path / "index.html").write_text("<title>Voicewell</title>")
        desk = a_front_desk(FakeRunPod([], SteppedClock()), tmp_path)

        response = desk.get("/")

        assert response.text == "<title>Voicewell</title>"


class TestStartingUp:
    def test_a_front_desk_missing_settings_stops_naming_every_one_and_no_value(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("RUNPOD_API_KEY", raising=False)
        monkeypatch.setenv("OWNER_PASS", " ")

        with pytest.raises(SystemExit) as stopped:
            main()

        said = str(stopped.value.code)
        assert "RUNPOD_API_KEY is missing" in said
        assert "OWNER_PASS is missing" in said


def run_gpus(runpod: FakeRunPod, *arguments: str) -> str:
    """What scripts/gpus prints, given `arguments`, renting from `runpod`."""
    return asyncio.run(gpus_command(list(arguments), runpod, runpod.clock))


class TestListingGpus:
    def test_it_lists_every_rented_gpu_with_whom_it_is_for_its_state_card_price_and_running_time(self) -> None:
        clock = SteppedClock()
        runpod = FakeRunPod([A4000, L4], clock)
        asyncio.run(runpod.rent(A4000, SESSION, A_YEAR_ON))
        asyncio.run(clock.step(65 * 60))
        asyncio.run(runpod.rent(L4, BenchJob("remake-hearings"), A_YEAR_ON))
        asyncio.run(clock.step(5 * 60))
        runpod.rented_outside(A4000, "my-experiment")
        runpod.rented_outside(L4, "my-notebook")
        runpod.rented_outside(A4000, "my-training")
        runpod.has_state("gpu-3", GpuState.WAITING)
        runpod.has_state("gpu-4", GpuState.STARTING)
        # A stopped GPU still bills for its disk.
        runpod.has_state("gpu-5", GpuState.STOPPED)

        listed = run_gpus(runpod, "list")

        assert listed == (
            "gpu-1: for a session, running, on an NVIDIA RTX A4000 at $0.25 an hour, for 1 h 10 min.\n"
            "gpu-2: for the Bench job remake-hearings, running, on an NVIDIA L4 at $0.43 an hour, for 0 h 05 min.\n"
            "gpu-3: for nothing of Voicewell's, waiting, on an NVIDIA RTX A4000 at $0.25 an hour, for 0 h 00 min.\n"
            "gpu-4: for nothing of Voicewell's, starting, on an NVIDIA L4 at $0.43 an hour, for 0 h 00 min.\n"
            "gpu-5: for nothing of Voicewell's, stopped, on an NVIDIA RTX A4000 at $0.25 an hour, for 0 h 00 min.\n"
        )

    def test_an_empty_account_says_nothing_is_rented(self) -> None:
        assert run_gpus(FakeRunPod([A4000], SteppedClock()), "list") == "Nothing is rented on the RunPod account.\n"

    def test_a_refused_key_is_named_with_where_to_set_it_up(self) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())
        runpod.refuses("Unauthorized")

        with pytest.raises(SystemExit) as stopped:
            run_gpus(runpod, "list")

        assert str(stopped.value) == (
            "RunPod refused the RunPod key saved in the Mac's Keychain (Unauthorized). "
            "Run scripts/set-up-accounts to save a working one."
        )

    def test_a_missing_key_is_named_with_where_to_set_it_up(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("RUNPOD_API_KEY", "")
        monkeypatch.setattr("sys.argv", ["gpus", "list"])

        with pytest.raises(SystemExit) as stopped:
            gpus.main()

        assert str(stopped.value) == (
            "No RunPod key is saved in the Mac's Keychain. Run scripts/set-up-accounts to save one."
        )


class TestAGpusRunpodLog:
    def test_it_prints_a_gpus_system_and_container_log(self) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())
        asyncio.run(runpod.rent(A4000, SESSION, A_YEAR_ON))
        runpod.has_runpod_log("gpu-1", "System: pulling the template\nContainer: listening on 8000\n")

        assert run_gpus(runpod, "log", "gpu-1") == "System: pulling the template\nContainer: listening on 8000\n"

    def test_an_ended_or_unknown_gpu_is_said_plainly(self) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())
        asyncio.run(runpod.rent(A4000, SESSION, A_YEAR_ON))
        asyncio.run(runpod.end("gpu-1"))

        assert run_gpus(runpod, "log", "gpu-1") + run_gpus(runpod, "log", "nope") == (
            "RunPod gave no log of gpu-1: no GPU of that name is rented now, or RunPod couldn't give it.\n"
            "RunPod gave no log of nope: no GPU of that name is rented now, or RunPod couldn't give it.\n"
        )

    def test_a_refused_key_is_named_with_where_to_set_it_up(self) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())
        asyncio.run(runpod.rent(A4000, SESSION, A_YEAR_ON))
        runpod.refuses("Unauthorized")

        with pytest.raises(SystemExit) as stopped:
            run_gpus(runpod, "log", "gpu-1")

        assert str(stopped.value) == (
            "RunPod refused the RunPod key saved in the Mac's Keychain (Unauthorized). "
            "Run scripts/set-up-accounts to save a working one."
        )


class TestEndingAGpu:
    def test_it_ends_a_bench_jobs_gpu_one_that_is_not_voicewells_a_stopped_one_and_a_stopped_sessions(self) -> None:
        runpod = FakeRunPod([A4000, L4], SteppedClock())
        asyncio.run(runpod.rent(L4, BenchJob("remake-hearings"), A_YEAR_ON))
        runpod.rented_outside(A4000, "my-experiment")
        runpod.rented_outside(A4000, "my-notebook")
        runpod.has_state("gpu-3", GpuState.STOPPED)
        asyncio.run(runpod.rent(A4000, SESSION, A_YEAR_ON))
        runpod.has_state("gpu-4", GpuState.STOPPED)

        ended = "".join(run_gpus(runpod, "end", gpu) for gpu in ["gpu-1", "gpu-2", "gpu-3", "gpu-4"])

        assert ended == (
            "gpu-1 is ended, and billed no more.\ngpu-2 is ended, and billed no more.\n"
            "gpu-3 is ended, and billed no more.\ngpu-4 is ended, and billed no more.\n"
        )
        assert runpod.running == {}

    @pytest.mark.parametrize("state", [GpuState.RUNNING, GpuState.STARTING])
    def test_it_refuses_a_sessions_gpu_and_leaves_it_running(self, state: GpuState) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())
        asyncio.run(runpod.rent(A4000, SESSION, A_YEAR_ON))
        runpod.has_state("gpu-1", state)

        with pytest.raises(SystemExit) as stopped:
            run_gpus(runpod, "end", "gpu-1")

        assert str(stopped.value) == (
            "gpu-1 is a session's GPU, so it is left running. Only the Front desk ends a session's GPU, because "
            "ending a session also means its Ending and the Host's Credits (ADR 132)."
        )
        assert runpod.running == {"gpu-1": A4000}

    def test_an_ended_or_unknown_gpu_was_already_gone(self) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())
        asyncio.run(runpod.rent(A4000, BenchJob("remake-hearings"), A_YEAR_ON))
        run_gpus(runpod, "end", "gpu-1")

        assert run_gpus(runpod, "end", "gpu-1") == "gpu-1 was already gone.\n"
        assert run_gpus(runpod, "end", "gpu-9") == "gpu-9 was already gone.\n"
