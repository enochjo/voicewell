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
    MARK_HEADER,
    OWNER_PASS_HEADER,
    START_PROGRESS,
    START_SESSION,
    DeployGateAnswer,
    GettingAGpu,
    GuestWayIn,
    NoSessionLiveOrStarting,
    SessionGone,
    SessionLiveOrStarting,
    SettingUp,
    StartFailed,
    Starting,
    StartProgress,
    WayIn,
)
from voicewell.renting import (
    CODE_PATH,
    HOST_PASS_ASK,
    INVITE_ASK,
    SESSION,
    BenchmarkJob,
    Card,
    GpuState,
    HostPassAnswer,
    InviteAnswer,
    RentedFor,
    Renting,
    Sessions,
    gpus_command,
)
from voicewell.renting.runpod.fake import FakeRunPod
from voicewell.renting.session_gpus.fake import FakeSessionGpus
from voicewell.startups.front_desk import front_desk

RTX_2000_ADA = Card("NVIDIA RTX 2000 Ada Generation", Decimal("0.24"), 16, "NVIDIA")
A4000 = Card("NVIDIA RTX A4000", Decimal("0.25"), 16, "NVIDIA")
A4500 = Card("NVIDIA RTX A4500", Decimal("0.26"), 20, "NVIDIA")
L4 = Card("NVIDIA L4", Decimal("0.43"), 24, "NVIDIA")
RTX_5090 = Card("NVIDIA GeForce RTX 5090", Decimal("1.40"), 32, "NVIDIA")
OWNER_PASS = "owner-pass-1"
SESSION_ADDRESS = "https://session.voicewell.test"
# The code the Front desk hands a session's GPU to run.
THE_CODE = b"Voicewell's code"
# When RunPod is to stop a GPU rented straight on the fake, far past any test's clock, so it keeps running.
A_YEAR_ON = datetime(2027, 1, 1, tzinfo=UTC)


def a_front_desk(runpod: FakeRunPod, gpus: FakeSessionGpus, phone_page_files: Path) -> TestClient:
    """The Front desk renting from `runpod`, reaching its sessions' GPUs through `gpus`, showing the Phone page in
    `phone_page_files` and handing out THE_CODE. Used as a context, so what it does between asks goes on."""
    # As the Front desk's startup builds it: today's build of hearing needs 16 GB.
    renting = Renting(runpod, runpod.clock, Sessions(gpus, 16))
    return TestClient(front_desk(renting, phone_page_files, OWNER_PASS, THE_CODE))


def session_gpus(runpod: FakeRunPod, *, ready: bool = True) -> FakeSessionGpus:
    """Sessions' GPUs rented on `runpod`, reached at the Session address. When `ready`, each started answers the Host
    pass ask with host-pass-1 and the invite ask with invite-1; otherwise none answers until made ready."""
    gpus = FakeSessionGpus(runpod, SESSION_ADDRESS)
    if ready:
        made_ready(gpus)
    return gpus


def made_ready(gpus: FakeSessionGpus) -> None:
    """From now on, every session's GPU started on `gpus` answers, as one whose session is ready."""
    gpus.answer(HOST_PASS_ASK, HostPassAnswer("host-pass-1"))
    gpus.answer(INVITE_ASK, InviteAnswer("invite-1"))


def rent(runpod: FakeRunPod, card: Card, rented_for: RentedFor) -> None:
    """Has `runpod` rent a GPU on `card` for `rented_for` straight away, as by an earlier Front desk or Benchmark job."""
    asyncio.run(runpod.rent_to_run(card, rented_for, "start-up", {}, A_YEAR_ON, lambda _request: None))


def a_clock() -> SteppedClock:
    """The Front desk's clock, moved only by the test, so nothing it waits for happens until the test says."""
    return SteppedClock.moved_only_by_steps()


def step(desk: TestClient, clock: SteppedClock, seconds: float) -> None:
    """Moves `clock` on by `seconds`, letting `desk` do what it waited for meanwhile."""
    assert desk.portal is not None, "the Front desk is used as a context"
    desk.portal.call(clock.step, seconds)


def start_a_session(desk: TestClient, owner_pass: str | None = OWNER_PASS) -> Response:
    """The Front desk's response to starting a session, carrying `owner_pass`, or none when it is None."""
    headers = {} if owner_pass is None else {OWNER_PASS_HEADER: owner_pass}
    return desk.request(START_SESSION.method, START_SESSION.path, headers=headers)


def started(desk: TestClient) -> str:
    """The mark a Phone keeps on starting a session with the Owner pass, as the Front desk answered it."""
    answer = START_SESSION.read(start_a_session(desk).text)
    assert isinstance(answer, Starting)
    return answer.mark


def progress(desk: TestClient, mark: str) -> StartProgress:
    """The Front desk's answer to a Phone asking how the start it keeps `mark` for is going."""
    response = desk.request(START_PROGRESS.method, START_PROGRESS.path, headers={MARK_HEADER: mark})
    return START_PROGRESS.read(response.text)


class TestStartingASession:
    def test_start_answers_at_once_and_progress_goes_from_getting_a_gpu_to_setting_up_to_the_hosts_way_in(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A4000], clock)
        gpus = session_gpus(runpod, ready=False)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            mark = started(desk)
            runpod.has_state("gpu-1", GpuState.STARTING)
            getting = progress(desk, mark)
            runpod.has_state("gpu-1", GpuState.RUNNING)
            setting_up = progress(desk, mark)
            made_ready(gpus)
            ready = progress(desk, mark)

        assert getting == GettingAGpu()
        assert setting_up == SettingUp()
        assert ready == WayIn(SESSION_ADDRESS, "host-pass-1")

    def test_a_session_starts_on_the_cheapest_free_card_that_meets_the_card_rule_whatever_order_the_catalog_lists_them(
        self, tmp_path: Path
    ) -> None:
        # Listed dearest first.
        runpod = FakeRunPod([L4, A4500, A4000, RTX_2000_ADA], a_clock())
        runpod.has_free(RTX_2000_ADA, 0)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            started(desk)

        assert list(runpod.running.values()) == [A4000]

    def test_a_card_just_over_the_price_limit_of_1_dollar_an_hour_is_never_rented(self, tmp_path: Path) -> None:
        # A Card's price includes its disk.
        card = Card("NVIDIA RTX PRO 5000 Blackwell", Decimal("1.0001"), 48, "NVIDIA")
        runpod = FakeRunPod([card], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            started(desk)

        assert list(runpod.running.values()) == []

    def test_when_no_card_that_meets_the_card_rule_is_free_the_session_does_not_start_and_no_gpu_is_left_running(
        self, tmp_path: Path
    ) -> None:
        # The RTX 5090, over the price limit, is free, and still never rented.
        runpod = FakeRunPod([RTX_2000_ADA, A4000, RTX_5090], a_clock())
        runpod.has_free(RTX_2000_ADA, 0)
        runpod.has_free(A4000, 0)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            answer = progress(desk, started(desk))

        assert answer == StartFailed("No GPU is free right now.")
        assert runpod.running == {}
        assert runpod.ended == {}

    def test_a_start_not_ready_in_10_minutes_fails_and_its_gpu_is_deleted(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A4000], clock)
        with a_front_desk(runpod, session_gpus(runpod, ready=False), tmp_path) as desk:
            mark = started(desk)
            step(desk, clock, 10 * 60 - 1)
            just_before = progress(desk, mark)
            step(desk, clock, 1)
            at_it = progress(desk, mark)

        assert just_before == SettingUp()
        assert at_it == StartFailed("The GPU didn't get ready in 10 minutes.")
        assert runpod.running == {}
        assert runpod.ended == {"gpu-1": A4000}

    def test_a_second_start_while_one_is_starting_or_live_joins_it_as_a_guest_and_rents_nothing(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        gpus = session_gpus(runpod, ready=False)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            hosts = started(desk)
            while_starting = started(desk)
            made_ready(gpus)
            hosts_way_in = progress(desk, hosts)
            once_live = started(desk)
            guests_ways_in = [progress(desk, while_starting), progress(desk, once_live)]

        assert hosts_way_in == WayIn(SESSION_ADDRESS, "host-pass-1")
        assert guests_ways_in == [GuestWayIn(SESSION_ADDRESS, "invite-1"), GuestWayIn(SESSION_ADDRESS, "invite-1")]
        assert runpod.running == {"gpu-1": A4000}

    def test_a_start_deletes_a_stopped_sessions_gpu_left_behind(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000, L4], a_clock())
        rent(runpod, L4, SESSION)
        runpod.has_state("gpu-1", GpuState.STOPPED)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            started(desk)

        assert runpod.ended == {"gpu-1": L4}
        assert runpod.running == {"gpu-2": A4000}

    def test_the_host_mark_gets_the_starting_phone_back_in_as_host_for_that_session_only(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            mark = started(desk)
            first = progress(desk, mark)
            after_a_reload = progress(desk, mark)
            # The session ends itself, and RunPod deletes its GPU.
            asyncio.run(runpod.end("gpu-1"))
            started(desk)
            in_the_next_session = progress(desk, mark)
            made_up = progress(desk, "made-up-mark")

        assert first == after_a_reload == WayIn(SESSION_ADDRESS, "host-pass-1")
        assert in_the_next_session == SessionGone()
        assert made_up == SessionGone()

    @pytest.mark.parametrize("owner_pass", [None, "owner-pass-2"])
    def test_a_start_without_the_owner_pass_is_refused_and_rents_no_gpu(
        self, tmp_path: Path, owner_pass: str | None
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            response = start_a_session(desk, owner_pass)

        assert response.status_code == 401
        assert runpod.running == {}
        assert runpod.ended == {}


def fetch_the_code(desk: TestClient, shared_secret: str | None) -> Response:
    """The Front desk's response to a session's GPU fetching its code, carrying `shared_secret`, or none when None."""
    headers = {} if shared_secret is None else {"Authorization": f"Bearer {shared_secret}"}
    return desk.get(CODE_PATH, headers=headers)


class TestHandingOutTheCode:
    def test_the_code_is_handed_out_only_with_the_shared_secret_of_the_session_starting_or_live(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        gpus = session_gpus(runpod, ready=False)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            before_any_session = fetch_the_code(desk, "made-up-secret")
            started(desk)
            shared_secret = gpus.shared_secrets["gpu-1"]
            while_starting = fetch_the_code(desk, shared_secret)
            refused = [fetch_the_code(desk, None), fetch_the_code(desk, "made-up-secret")]
            made_ready(gpus)
            once_live = fetch_the_code(desk, shared_secret)
            # The session ends itself, and RunPod deletes its GPU.
            asyncio.run(runpod.end("gpu-1"))
            once_ended = fetch_the_code(desk, shared_secret)

        assert [response.content for response in (while_starting, once_live)] == [THE_CODE, THE_CODE]
        assert [response.status_code for response in (before_any_session, *refused, once_ended)] == [401, 401, 401, 401]


def ask_the_deploy_gate(desk: TestClient) -> DeployGateAnswer:
    """The Front desk's answer to the deploy gate, read as its definition reads it."""
    return DEPLOY_GATE.read(desk.request(DEPLOY_GATE.method, DEPLOY_GATE.path).text)


class TestWaitingToDeploy:
    def test_the_front_desk_says_a_session_is_live_until_its_gpu_is_ended(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            before = ask_the_deploy_gate(desk)
            started(desk)
            during = ask_the_deploy_gate(desk)
            asyncio.run(runpod.end("gpu-1"))
            after = ask_the_deploy_gate(desk)

        assert before == NoSessionLiveOrStarting()
        assert during == SessionLiveOrStarting()
        assert after == NoSessionLiveOrStarting()

    def test_runpod_stops_a_sessions_gpu_once_the_longest_run_has_passed_since_it_was_rented_and_it_is_no_longer_live(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A4000], clock)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            step(desk, clock, 5 * 60)
            started(desk)
            # The setting, 2 hours.
            step(desk, clock, (timedelta(hours=2) - timedelta(seconds=1)).total_seconds())
            just_before = ask_the_deploy_gate(desk)
            step(desk, clock, 1)
            at_it = ask_the_deploy_gate(desk)

        assert just_before == SessionLiveOrStarting()
        assert at_it == NoSessionLiveOrStarting()
        assert [gpu.state for gpu in asyncio.run(runpod.rented())] == [GpuState.STOPPED]


def run_gpus(runpod: FakeRunPod, *arguments: str) -> str:
    """What scripts/gpus prints, given `arguments`, renting from `runpod`."""
    return asyncio.run(gpus_command(list(arguments), runpod, runpod.clock))


class TestEndingAGpu:
    def test_it_ends_a_bench_jobs_gpu_one_that_is_not_voicewells_a_stopped_one_and_a_stopped_sessions(self) -> None:
        runpod = FakeRunPod([A4000, L4], SteppedClock())
        rent(runpod, L4, BenchmarkJob("make-model-outputs"))
        runpod.rented_outside(A4000, "my-experiment")
        runpod.rented_outside(A4000, "my-notebook")
        runpod.has_state("gpu-3", GpuState.STOPPED)
        rent(runpod, A4000, SESSION)
        runpod.has_state("gpu-4", GpuState.STOPPED)

        ended = "".join(run_gpus(runpod, "end", gpu) for gpu in ["gpu-1", "gpu-2", "gpu-3", "gpu-4"])

        assert ended == (
            "gpu-1 is ended, and billed no more.\ngpu-2 is ended, and billed no more.\n"
            "gpu-3 is ended, and billed no more.\ngpu-4 is ended, and billed no more.\n"
        )
        assert runpod.running == {}

    def test_it_refuses_a_sessions_gpu_and_leaves_it_running(self) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())
        rent(runpod, A4000, SESSION)

        with pytest.raises(SystemExit) as stopped:
            run_gpus(runpod, "end", "gpu-1")

        assert str(stopped.value) == (
            "gpu-1 is a session's GPU, so it is left running. Only the Front desk ends a session's GPU, because "
            "ending a session also means its Ending and the Host's Credits."
        )
        assert runpod.running == {"gpu-1": A4000}
