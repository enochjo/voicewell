"""The Front desk, from the outside: its web interface; scripts/gpus, which sees and ends what Renting rents;
scripts/credits, the owner's commands for Accounts' Credits and Gifts; and scripts/sessions, for live sessions and the
Session cap. RunPod, a session's GPU, Google sign-in, the
Home shelf and the clock are faked, and its database is real, in a test's own folder."""

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote

import pytest
from httpx2 import HTTPStatusError, Response
from starlette.testclient import TestClient

from voicewell.accounts.google_sign_in import GoogleAccount
from voicewell.accounts.google_sign_in.fake import FakeGoogleSignIn
from voicewell.clock.stepped import SteppedClock
from voicewell.credits.command import credits_command
from voicewell.credits.stripe.fake import FakeStripe
from voicewell.home_shelf.fake import FakeHomeShelf
from voicewell.phone_link import (
    ACCOUNT,
    BECOME_A_MEMBER,
    DELETE_ACCOUNT,
    BUY,
    BUY_OFFER_HEADER,
    GOOGLE_ID_TOKEN_HEADER,
    GROUP_HEADER,
    GROUP_NAME_HEADER,
    GROUPS,
    INVITE_HEADER,
    MAKE_GROUP,
    MARK_HEADER,
    REFUND,
    SESSION_ADDRESS_HEADER,
    SIGN_IN,
    SIGN_IN_HEADER,
    SIGN_OUT,
    START_PROGRESS,
    START_SESSION,
    AccountDeleted,
    AllRoomsBusy,
    BecameAMember,
    CheckoutOpened,
    DeleteAccountAnswer,
    DeletionHeld,
    EndStartAnswer,
    ReceiptAnswer,
    ReceiptKept,
    ReceiptNotYet,
    END_START,
    SESSION_RECEIPT,
    GettingAGpu,
    GroupMade,
    Groups,
    GuestWayIn,
    MembershipRefused,
    Receipt,
    RefundAnswer,
    Refunded,
    RefundHeld,
    SessionGone,
    SettingUp,
    SignedIn,
    SignedOut,
    SignInState,
    StartEnded,
    StartFailed,
    Starting,
    StartProgress,
    WayIn,
)
from voicewell.renting import (
    CODE_PATH,
    CREDITS_LOW_ASK,
    END_ASK,
    HAIKU_USED_ASK,
    HOST_PASS_ASK,
    INVITE_ASK,
    SESSION,
    Card,
    CreditsLowAnswer,
    EndingAnswer,
    GpuState,
    HaikuUsedAnswer,
    HostPassAnswer,
    InviteAnswer,
    RentedFor,
    gpus_command,
)
from voicewell.renting.cloudflare.fake import FakeCloudflare
from voicewell.renting.command import sessions_command
from voicewell.renting.runpod.fake import FakeRunPod
from voicewell.renting.session_gpus.fake import FakeSessionGpus
from voicewell.startups.front_desk import STRIPE_PATH, FrontDesk, assembled, front_desk
from voicewell.voice_files import VoiceFiles, through_the_front_desk

RTX_2000_ADA = Card("NVIDIA RTX 2000 Ada Generation", Decimal("0.24"), 16, "NVIDIA")
A4000 = Card("NVIDIA RTX A4000", Decimal("0.25"), 16, "NVIDIA")
A4500 = Card("NVIDIA RTX A4500", Decimal("0.26"), 20, "NVIDIA")
L4 = Card("NVIDIA L4", Decimal("0.43"), 24, "NVIDIA")
RTX_5090 = Card("NVIDIA GeForce RTX 5090", Decimal("1.40"), 32, "NVIDIA")
# A Card whose GPU costs exactly 1 cent a minute.
A5000 = Card("NVIDIA RTX A5000", Decimal("0.60"), 24, "NVIDIA")
GOOGLE_CLIENT_ID = "voicewell-client.apps.googleusercontent.test"
# Google sign-in for Voicewell's client, which signs in anyone with a Google account.
GOOGLE = FakeGoogleSignIn(GOOGLE_CLIENT_ID)
# The owner's Google account, named in the Front desk's settings by its email, and someone else's.
OWNER = GoogleAccount("google-id-1", "Enoch", "owner@voicewell.test")
SOMEONE = GoogleAccount("google-id-2", "Sam", "sam@voicewell.test")
SOMEONE_ELSE = GoogleAccount("google-id-3", "Ana", "ana@voicewell.test")
# The Session addresses Cloudflare's fake makes for the first and second sessions.
FIRST_ADDRESS = "https://session-1.voicewell.test"
SECOND_ADDRESS = "https://session-2.voicewell.test"
# The code the Front desk hands a session's GPU to run.
THE_CODE = b"Voicewell's code"
# When RunPod is to stop a GPU rented straight on the fake, far past any test's clock, so it keeps running.
A_YEAR_ON = datetime(2027, 1, 1, tzinfo=UTC)


def a_front_desk(
    runpod: FakeRunPod,
    gpus: FakeSessionGpus,
    folder: Path,
    shelf: FakeHomeShelf | None = None,
    stripe: FakeStripe | None = None,
    voices: FakeHomeShelf | None = None,
) -> TestClient:
    """The Front desk on these fakes, its database and Phone page in `folder`, OWNER its owner, handing out THE_CODE;
    used as a context, so it goes on between asks, and a second one on the same `folder` is it restarted."""
    desk = put_together_in(folder, runpod, gpus, shelf=shelf, stripe=stripe, voices=voices)
    return TestClient(front_desk(desk, folder, THE_CODE))


def put_together_in(
    folder: Path,
    runpod: FakeRunPod,
    gpus: FakeSessionGpus,
    *,
    shelf: FakeHomeShelf | None = None,
    stripe: FakeStripe | None = None,
    voices: FakeHomeShelf | None = None,
) -> FrontDesk:
    """The Front desk's modules, as its startup puts them together, on its database on a disk in `folder`, as
    a_front_desk describes; the owner's commands run beside it through these."""
    disk = folder / "disk"
    disk.mkdir(exist_ok=True)
    clock = runpod.clock
    return assembled(
        runpod,
        gpus,
        gpus.cloudflare,
        clock,
        disk / "front-desk.sqlite3",
        shelf or FakeHomeShelf(clock),
        voices or FakeHomeShelf(clock),
        stripe or FakeStripe(test_mode=True),
        GOOGLE,
        OWNER.email,
        # Today's build of hearing needs 16 GB.
        16,
    )


def run_credits(folder: Path, *arguments: str) -> str:
    """What scripts/credits prints, given `arguments`, run on the Front desk's machine beside the Front desk whose
    database is in `folder`, on its own clock, which starts at midnight UTC on 1 January 2026."""
    runpod = FakeRunPod([], SteppedClock())
    desk = put_together_in(folder, runpod, FakeSessionGpus(runpod, FakeCloudflare()))
    return credits_command(list(arguments), desk.accounts, desk.credits)


def session_gpus(runpod: FakeRunPod, *, ready: bool = True) -> FakeSessionGpus:
    """Sessions' GPUs rented on `runpod`, each reached through its tunnel on a Cloudflare of their own. When `ready`, each started answers the Host
    pass ask with host-pass-1 and the invite ask with invite-1; otherwise none answers until made ready."""
    gpus = FakeSessionGpus(runpod, FakeCloudflare())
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


def sign_in(desk: TestClient, id_token: str) -> SignInState:
    """The Front desk's answer to a Phone signing in with `id_token`, as Google's sign-in button gave it."""
    response = desk.request(SIGN_IN.method, SIGN_IN.path, headers={GOOGLE_ID_TOKEN_HEADER: id_token})
    return SIGN_IN.read(response.text)


def signed_in(desk: TestClient, account: GoogleAccount) -> str:
    """The sign-in mark a Phone keeps on signing in as `account`."""
    answer = sign_in(desk, GOOGLE.signed(account))
    assert isinstance(answer, SignedIn)
    return answer.mark


def whether_signed_in(desk: TestClient, mark: str) -> SignInState:
    """The Front desk's answer to a Phone sending `mark` asking whether it is signed in, as it does on opening."""
    response = desk.request(ACCOUNT.method, ACCOUNT.path, headers={SIGN_IN_HEADER: mark})
    return ACCOUNT.read(response.text)


def sign_out(desk: TestClient, mark: str) -> SignInState:
    """The Front desk's answer to a Phone sending `mark` signing out."""
    return SIGN_OUT.read(desk.request(SIGN_OUT.method, SIGN_OUT.path, headers={SIGN_IN_HEADER: mark}).text)


# What Buy offers, in cents, and what each gets, at Stripe's standard US fee of 2.9% and 30 cents, less the 10% Cut.
BUY_AMOUNTS = (500, 1000, 2000, 5000)
BREAKDOWNS = (
    "You pay $5.00, Stripe takes $0.45, Voicewell takes $0.45, you get $4.10.",
    "You pay $10.00, Stripe takes $0.59, Voicewell takes $0.94, you get $8.47.",
    "You pay $20.00, Stripe takes $0.88, Voicewell takes $1.91, you get $17.21.",
    "You pay $50.00, Stripe takes $1.75, Voicewell takes $4.82, you get $43.43.",
)


def buy(desk: TestClient, mark: str, cents: int) -> Response:
    """The Front desk's response to a Phone signed in with `mark` tapping Buy on the offer of paying `cents`."""
    return buy_offer(desk, mark, str(BUY_AMOUNTS.index(cents)))


def buy_offer(desk: TestClient, mark: str, offer: str) -> Response:
    """The Front desk's response to a Phone signed in with `mark` tapping Buy on the offer at the place `offer`."""
    return desk.request(BUY.method, BUY.path, headers={SIGN_IN_HEADER: mark, BUY_OFFER_HEADER: offer})


def bought(desk: TestClient, stripe: FakeStripe, mark: str, cents: int, fee_cents: int) -> None:
    """A Phone signed in with `mark` buys `cents` of Credits, Stripe taking `fee_cents`, and Stripe tells the Front
    desk once it is paid."""
    answer = BUY.read(buy(desk, mark, cents).text)
    assert isinstance(answer, CheckoutOpened)
    delivered(desk, *stripe.pay(answer.address, fee_cents))


def delivered(desk: TestClient, body: bytes, headers: dict[str, str]) -> Response:
    """The Front desk's response to Stripe delivering `body` with `headers` to it."""
    return desk.post(STRIPE_PATH, content=body, headers=headers)


# The permanent id of the owner's Group, the one every session was held for before Groups could be made.
TRIAL = "trial"


def start_a_session(desk: TestClient, mark: str | None, group: str = TRIAL) -> Response:
    """The Front desk's response to starting a session for `group` from a Phone signed in with `mark`, or signed out
    when None."""
    headers = {GROUP_HEADER: group} if mark is None else {SIGN_IN_HEADER: mark, GROUP_HEADER: group}
    return desk.request(START_SESSION.method, START_SESSION.path, headers=headers)


def started(desk: TestClient, folder: Path, group: str = TRIAL, host: GoogleAccount = OWNER) -> str:
    """The mark a Phone keeps on starting a session for `group` signed in as `host`, given a $5.00 Gift first, as the
    Front desk keeping its database in `folder` answered it."""
    return start_answered(desk, folder, group, host).mark


def start_answered(desk: TestClient, folder: Path, group: str = TRIAL, host: GoogleAccount = OWNER) -> Starting:
    """The Front desk's answer to a Phone starting a session for `group` signed in as `host`, given a $5.00 Gift first,
    the Front desk keeping its database in `folder`."""
    mark = signed_in(desk, host)
    run_credits(folder, "gift", host.email, "5", "to start")
    answer = START_SESSION.read(start_a_session(desk, mark, group).text)
    assert isinstance(answer, Starting)
    return answer


def starting(desk: TestClient, mark: str, group: str) -> str:
    """The mark a Phone signed in with `mark` keeps on starting a session for `group`."""
    answer = START_SESSION.read(start_a_session(desk, mark, group).text)
    assert isinstance(answer, Starting)
    return answer.mark


def groups(desk: TestClient, mark: str) -> Groups:
    """The Front desk's answer to a Phone signed in with `mark` asking for its Account's Groups, as Start does."""
    return GROUPS.read(desk.request(GROUPS.method, GROUPS.path, headers={SIGN_IN_HEADER: mark}).text)


def make_a_group(desk: TestClient, mark: str | None, name: str) -> Response:
    """The Front desk's response to a Phone signed in with `mark`, or signed out when None, making a Group named
    `name`, as typed at Start and sent as the Phone page sends it."""
    headers = (
        {GROUP_NAME_HEADER: quote(name)} if mark is None else {SIGN_IN_HEADER: mark, GROUP_NAME_HEADER: quote(name)}
    )
    return desk.request(MAKE_GROUP.method, MAKE_GROUP.path, headers=headers)


def made(desk: TestClient, mark: str, name: str) -> GroupMade:
    """The Group a Phone signed in with `mark` makes, named `name`."""
    return MAKE_GROUP.read(make_a_group(desk, mark, name).text)


def voices_of(desk: TestClient, shared_secret: str) -> VoiceFiles:
    """The voice files a session's GPU holding `shared_secret` reaches at `desk`, as it reaches them."""
    return through_the_front_desk(desk, {"Authorization": f"Bearer {shared_secret}"})


def become_a_member(desk: TestClient, mark: str | None, session_address: str, invite: str) -> Response:
    """The Front desk's response to a Guest's Phone signed in with `mark`, or signed out when None, becoming a Member
    of the Group of the session it is in at `session_address`, which let it in with `invite`."""
    headers = {SESSION_ADDRESS_HEADER: session_address, INVITE_HEADER: invite}
    if mark is not None:
        headers[SIGN_IN_HEADER] = mark
    return desk.request(BECOME_A_MEMBER.method, BECOME_A_MEMBER.path, headers=headers)


def session_receipt(desk: TestClient, mark: str) -> ReceiptAnswer:
    """The Front desk's answer to a Phone keeping `mark` asking for its ended session's Receipt, as Ended does."""
    response = desk.request(SESSION_RECEIPT.method, SESSION_RECEIPT.path, headers={MARK_HEADER: mark})
    return SESSION_RECEIPT.read(response.text)


def end_start(desk: TestClient, mark: str) -> EndStartAnswer:
    """The Front desk's answer to a Phone keeping `mark` tapping End session while its session starts."""
    response = desk.request(END_START.method, END_START.path, headers={MARK_HEADER: mark})
    return END_START.read(response.text)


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
            mark = started(desk, tmp_path)
            runpod.has_state("gpu-1", GpuState.STARTING)
            getting = progress(desk, mark)
            step(desk, clock, 50)
            runpod.has_state("gpu-1", GpuState.RUNNING)
            setting_up = progress(desk, mark)
            made_ready(gpus)
            ready = progress(desk, mark)

        # With no Receipt yet, a start-up is expected to take 3 minutes; each answer says how long this one has run.
        assert getting == GettingAGpu(expected_seconds=180, elapsed_seconds=0)
        assert setting_up == SettingUp(expected_seconds=180, elapsed_seconds=50)
        assert ready == WayIn(FIRST_ADDRESS, "host-pass-1")

    def test_a_start_up_is_expected_to_take_as_long_as_the_start_ups_of_recent_receipts_took(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        gpus = session_gpus(runpod, ready=False)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            hosts = started(desk, tmp_path)
            # Ready 3 min 30 s after renting: 4 start-up minutes begun. A minute begun is about half a minute less.
            step_minutes(desk, clock, 3)
            step(desk, clock, 30)
            made_ready(gpus)
            progress(desk, hosts)
            step_minutes(desk, clock, 2)
            asyncio.run(runpod.end("gpu-1"))
            step(desk, clock, 60)
            gpus.stops_answering(HOST_PASS_ASK)
            gpus.stops_answering(INVITE_ASK)
            second = starting(desk, signed_in(desk, OWNER), TRIAL)
            runpod.has_state("gpu-2", GpuState.STARTING)
            step(desk, clock, 10)
            answer = progress(desk, second)

        assert answer == GettingAGpu(expected_seconds=210, elapsed_seconds=10)

    def test_a_session_starts_on_the_cheapest_free_card_that_meets_the_card_rule_whatever_order_the_catalog_lists_them(
        self, tmp_path: Path
    ) -> None:
        # Listed dearest first.
        runpod = FakeRunPod([L4, A4500, A4000, RTX_2000_ADA], a_clock())
        runpod.has_free(RTX_2000_ADA, 0)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            started(desk, tmp_path)

        assert list(runpod.running.values()) == [A4000]

    def test_a_card_just_over_the_price_limit_of_1_dollar_an_hour_is_never_rented(self, tmp_path: Path) -> None:
        # A Card's price includes its disk.
        card = Card("NVIDIA RTX PRO 5000 Blackwell", Decimal("1.0001"), 48, "NVIDIA")
        runpod = FakeRunPod([card], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            mark = signed_in(desk, OWNER)
            run_credits(tmp_path, "gift", OWNER.email, "5", "to start")
            answer = START_SESSION.read(start_a_session(desk, mark).text)

        assert answer == StartFailed("No GPU is free right now.")
        assert list(runpod.running.values()) == []

    def test_when_no_card_that_meets_the_card_rule_is_free_the_session_does_not_start_and_no_gpu_is_left_running(
        self, tmp_path: Path
    ) -> None:
        # The RTX 5090, over the price limit, is free, and still never rented.
        runpod = FakeRunPod([RTX_2000_ADA, A4000, RTX_5090], a_clock())
        runpod.has_free(RTX_2000_ADA, 0)
        runpod.has_free(A4000, 0)
        gpus = session_gpus(runpod)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            mark = signed_in(desk, OWNER)
            run_credits(tmp_path, "gift", OWNER.email, "5", "to start")
            answer = START_SESSION.read(start_a_session(desk, mark).text)

        # Answered at once, the start leaving no mark to follow.
        assert answer == StartFailed("No GPU is free right now.")
        assert runpod.running == {}
        assert runpod.ended == {}
        assert gpus.cloudflare.tunnels == {}

    def test_a_start_not_ready_in_10_minutes_fails_and_its_gpu_and_tunnel_are_deleted(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A4000], clock)
        gpus = session_gpus(runpod, ready=False)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            mark = started(desk, tmp_path)
            step(desk, clock, 10 * 60 - 1)
            just_before = progress(desk, mark)
            step(desk, clock, 1)
            at_it = progress(desk, mark)

        assert just_before == SettingUp(expected_seconds=180, elapsed_seconds=10 * 60 - 1)
        assert at_it == StartFailed("The GPU didn't get ready in 10 minutes.")
        assert runpod.running == {}
        assert runpod.ended == {"gpu-1": A4000}
        assert gpus.cloudflare.tunnels == {}

    def test_runpod_stops_a_sessions_gpu_once_the_longest_run_has_passed_since_it_was_rented_and_it_is_gone(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A4000], clock)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            step(desk, clock, 5 * 60)
            mark = started(desk, tmp_path)
            # The setting, 2 hours.
            step(desk, clock, (timedelta(hours=2) - timedelta(seconds=1)).total_seconds())
            just_before = progress(desk, mark)
            step(desk, clock, 1)
            at_it = progress(desk, mark)

        assert just_before == WayIn(FIRST_ADDRESS, "host-pass-1")
        assert at_it == SessionGone()
        assert [gpu.state for gpu in asyncio.run(runpod.rented())] == [GpuState.STOPPED]

    def test_a_second_start_for_the_group_starting_or_live_joins_it_as_a_guest_and_rents_nothing(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        gpus = session_gpus(runpod, ready=False)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            hosts = started(desk, tmp_path)
            while_starting = started(desk, tmp_path)
            made_ready(gpus)
            hosts_way_in = progress(desk, hosts)
            once_live = started(desk, tmp_path)
            guests_ways_in = [progress(desk, while_starting), progress(desk, once_live)]
            answered_as_host = start_answered(
                desk, tmp_path, made(desk, signed_in(desk, SOMEONE), "Book club").group, SOMEONE
            )
            answered_as_guest = START_SESSION.read(start_a_session(desk, signed_in(desk, OWNER)).text)

        assert hosts_way_in == WayIn(FIRST_ADDRESS, "host-pass-1")
        assert guests_ways_in == [GuestWayIn(FIRST_ADDRESS, "invite-1"), GuestWayIn(FIRST_ADDRESS, "invite-1")]
        assert answered_as_host.hosting
        assert isinstance(answered_as_guest, Starting) and not answered_as_guest.hosting

    def test_the_start_answer_carries_the_session_address_and_the_invite_link_from_the_first_answer(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod, ready=False), tmp_path) as desk:
            hosts = start_answered(desk, tmp_path)
            # A Member starting it meanwhile is given the same, to invite with too.
            joined = START_SESSION.read(start_a_session(desk, signed_in(desk, OWNER)).text)

        assert isinstance(joined, Starting)
        assert hosts.session_address == joined.session_address == FIRST_ADDRESS
        assert hosts.invite == joined.invite
        # The invite is never the Host mark, which is never shared.
        assert hosts.invite not in ("", hosts.mark)

    def test_an_early_guests_invite_is_let_in_to_a_session_still_starting_and_told_once_the_host_ended_it(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        gpus = session_gpus(runpod, ready=False)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            hosts = start_answered(desk, tmp_path)
            runpod.has_state("gpu-1", GpuState.STARTING)
            getting = progress(desk, hosts.invite)
            runpod.has_state("gpu-1", GpuState.RUNNING)
            setting_up = progress(desk, hosts.invite)
            made_ready(gpus)
            ready = progress(desk, hosts.invite)
            # A link the Host's page made from the session's own invite, as one reopened once ready does, lets in too.
            from_the_sessions_invite = progress(desk, "invite-1")
            end_start(desk, hosts.mark)
            ended = progress(desk, hosts.invite)

        assert isinstance(getting, GettingAGpu) and isinstance(setting_up, SettingUp)
        assert ready == from_the_sessions_invite == GuestWayIn(FIRST_ADDRESS, "invite-1")
        assert ended == SessionGone()

    def test_a_stopped_sessions_gpu_is_deleted_when_the_front_desk_starts_and_hourly(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A4000, L4], clock)
        rent(runpod, L4, SESSION)
        runpod.has_state("gpu-1", GpuState.STOPPED)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            on_starting = dict(runpod.ended)
            rent(runpod, A4000, SESSION)
            runpod.has_state("gpu-2", GpuState.STOPPED)
            step(desk, clock, 60 * 60)

        assert on_starting == {"gpu-1": L4}
        assert runpod.ended == {"gpu-1": L4, "gpu-2": A4000}

    def test_a_start_deletes_a_stopped_sessions_gpu_left_behind(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000, L4], a_clock())
        rent(runpod, L4, SESSION)
        runpod.has_state("gpu-1", GpuState.STOPPED)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            started(desk, tmp_path)

        assert runpod.ended == {"gpu-1": L4}
        assert runpod.running == {"gpu-2": A4000}

    def test_the_host_mark_gets_the_starting_phone_back_in_as_host_for_that_session_only(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            mark = started(desk, tmp_path)
            first = progress(desk, mark)
            after_a_reload = progress(desk, mark)
            # The session ends itself, and RunPod deletes its GPU.
            asyncio.run(runpod.end("gpu-1"))
            started(desk, tmp_path)
            in_the_next_session = progress(desk, mark)
            made_up = progress(desk, "made-up-mark")

        assert first == after_a_reload == WayIn(FIRST_ADDRESS, "host-pass-1")
        assert in_the_next_session == SessionGone()
        assert made_up == SessionGone()

    def test_an_account_without_10_minutes_of_credits_on_the_card_free_is_refused_told_so_and_nothing_is_rented(
        self, tmp_path: Path
    ) -> None:
        # No RTX 2000 Ada ($0.24 an hour) is free, so the A4000 ($0.25) is rented: 10 minutes of it is 5 cents, and
        # Haiku's allowance 10 cents more; Credits short of that are told what it needs, as no dearer Card is tried.
        runpod = FakeRunPod([L4, RTX_2000_ADA, A4000], a_clock())
        runpod.has_free(RTX_2000_ADA, 0)
        gpus = session_gpus(runpod)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            mark = signed_in(desk, SOMEONE)
            book_club = made(desk, mark, "Book club").group
            with_nothing = START_SESSION.read(start_a_session(desk, mark, book_club).text)
            # Enough for the RTX 2000 Ada's first 10 minutes, though not the A4000's.
            run_credits(tmp_path, "gift", SOMEONE.email, "0.14", "almost enough")
            a_cent_short = START_SESSION.read(start_a_session(desk, mark, book_club).text)
            refused_running = dict(runpod.running)
            refused_tunnels = dict(gpus.cloudflare.tunnels)
            run_credits(tmp_path, "gift", SOMEONE.email, "0.01", "enough")
            with_enough = START_SESSION.read(start_a_session(desk, mark, book_club).text)

        assert with_nothing == StartFailed(
            "Starting a session needs $0.14 of Credits, enough for its first 10 minutes. You have $0.00. Buy Credits "
            "to start one."
        )
        assert a_cent_short == StartFailed(
            "Starting a session needs $0.15 of Credits, enough for its first 10 minutes. You have $0.14. Buy Credits "
            "to start one."
        )
        assert refused_running == {}
        assert refused_tunnels == {}
        assert isinstance(with_enough, Starting)
        assert runpod.running == {"gpu-1": A4000}

    def test_a_start_from_a_phone_not_signed_in_is_refused_and_rents_no_gpu(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            answers = [START_SESSION.read(start_a_session(desk, mark).text) for mark in (None, "made-up-mark")]

        assert answers == [StartFailed("Sign in with Google to start a session.")] * 2
        assert runpod.running == {}


class TestGroupsAtStart:
    def test_the_trial_group_is_the_owners_alone_and_its_sessions_keep_its_enrolled_voices(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        gpus = session_gpus(runpod)
        shelf = FakeHomeShelf(runpod.clock)
        shelf.files = {"trial/ann": b"Ann's voice"}
        with a_front_desk(runpod, gpus, tmp_path, voices=shelf) as desk:
            owners = groups(desk, signed_in(desk, OWNER))
            someones = groups(desk, signed_in(desk, SOMEONE))
            started(desk, tmp_path, TRIAL)
            reached = voices_of(desk, gpus.shared_secrets["gpu-1"]).every()
        with a_front_desk(runpod, gpus, tmp_path) as restarted:
            after_a_restart = groups(restarted, signed_in(restarted, OWNER))

        assert owners == after_a_restart == Groups((TRIAL,), ("Trial",))
        assert someones == Groups((), ())
        # The trial Group's Enrolled voices are kept in its folder, by its permanent id.
        assert {voice: kept.content for voice, kept in reached.items()} == {"ann": b"Ann's voice"}

    def test_a_group_made_at_start_is_listed_for_its_maker_alone_and_its_session_is_held_for_it_by_name(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        gpus = session_gpus(runpod)
        shelf = FakeHomeShelf(runpod.clock)
        with a_front_desk(runpod, gpus, tmp_path, voices=shelf) as desk:
            owner = signed_in(desk, OWNER)
            book_club = made(desk, owner, "  독서 모임 ")
            owners = groups(desk, owner)
            someones = groups(desk, signed_in(desk, SOMEONE))
            started(desk, tmp_path, book_club.group)
            voices_of(desk, gpus.shared_secrets["gpu-1"]).create("ann", b"Ann's voice")

        assert book_club.name == "독서 모임"
        assert owners == Groups((TRIAL, book_club.group), ("Trial", "독서 모임"))
        assert someones == Groups((), ())
        assert shelf.files == {f"{book_club.group}/ann": b"Ann's voice"}
        # The session tells every Phone in it the Group's name.
        assert gpus.group_names == {"gpu-1": "독서 모임"}

    def test_a_phone_signed_out_makes_no_group(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            refused = make_a_group(desk, None, "Book club")
            owners = groups(desk, signed_in(desk, OWNER))

        assert refused.status_code == 401
        assert owners == Groups((TRIAL,), ("Trial",))

    def test_a_start_for_a_group_the_account_is_no_member_of_is_refused_and_rents_no_gpu(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            someones = made(desk, signed_in(desk, SOMEONE), "Book club")
            owner = signed_in(desk, OWNER)
            responses = [start_a_session(desk, owner, someones.group), start_a_session(desk, owner, "made-up-group")]

        assert [response.status_code for response in responses] == [401, 401]
        assert runpod.running == {}


def run_sessions(folder: Path, runpod: FakeRunPod, gpus: FakeSessionGpus, *arguments: str) -> str:
    """What scripts/sessions prints, given `arguments`, run on the Front desk's machine beside the Front desk whose
    database is in `folder`, renting from `runpod` and reaching sessions' GPUs through `gpus`."""
    desk = put_together_in(folder, runpod, gpus)
    return asyncio.run(sessions_command(list(arguments), desk.renting, desk.accounts))


class TestSeveralSessionsAtOnce:
    def test_two_groups_sessions_run_at_once_each_with_its_own_address_shared_secret_voices_and_charges(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        gpus = session_gpus(runpod)
        shelf = FakeHomeShelf(clock)
        shelf.files = {"trial/ann": b"Ann's voice"}
        with a_front_desk(runpod, gpus, tmp_path, voices=shelf) as desk:
            owners = started(desk, tmp_path, TRIAL)
            book_club = made(desk, signed_in(desk, SOMEONE), "Book club")
            sams = started(desk, tmp_path, book_club.group, SOMEONE)
            ways_in = [progress(desk, owners), progress(desk, sams)]
            voices = [sorted(voices_of(desk, gpus.shared_secrets[gpu]).every()) for gpu in ("gpu-1", "gpu-2")]
            step_minutes(desk, clock, 2)
            # Sam's session ends itself at 2:00, and RunPod deletes its GPU.
            asyncio.run(runpod.end("gpu-2"))
            step(desk, clock, 60)
            held = [credits_held(desk, signed_in(desk, OWNER)), credits_held(desk, signed_in(desk, SOMEONE))]

        assert ways_in == [WayIn(FIRST_ADDRESS, "host-pass-1"), WayIn(SECOND_ADDRESS, "host-pass-1")]
        assert gpus.shared_secrets["gpu-1"] != gpus.shared_secrets["gpu-2"]
        assert voices == [["ann"], []]
        # The owner's session is in its 4th minute; Sam's was charged 3 minutes once found ended.
        assert held == ["$4.96", "$4.97"]
        assert list(runpod.running) == ["gpu-1"]

    def test_up_to_5_sessions_run_at_once_and_a_start_past_that_is_refused_as_all_rooms_busy_and_charged_nothing(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        gpus = session_gpus(runpod)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            owner = signed_in(desk, OWNER)
            for name in ("One", "Two", "Three", "Four"):
                started(desk, tmp_path, made(desk, owner, name).group)
            started(desk, tmp_path, TRIAL)
            sams = signed_in(desk, SOMEONE)
            book_club = made(desk, sams, "Book club")
            run_credits(tmp_path, "gift", SOMEONE.email, "5", "to start")
            refused = START_SESSION.read(start_a_session(desk, sams, book_club.group).text)
            held = credits_held(desk, sams)

        assert refused == AllRoomsBusy()
        assert held == "$5.00"
        assert len(runpod.running) == 5
        assert len(gpus.cloudflare.tunnels) == 5

    def test_the_owner_sets_the_session_cap_from_the_terminal(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        gpus = session_gpus(runpod)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            lowered = run_sessions(tmp_path, runpod, gpus, "cap", "1")
            started(desk, tmp_path)
            sams = signed_in(desk, SOMEONE)
            book_club = made(desk, sams, "Book club")
            run_credits(tmp_path, "gift", SOMEONE.email, "5", "to start")
            refused = START_SESSION.read(start_a_session(desk, sams, book_club.group).text)
            raised = run_sessions(tmp_path, runpod, gpus, "cap", "2")
            allowed = START_SESSION.read(start_a_session(desk, sams, book_club.group).text)

        assert lowered == "The Session cap is now 1.\n"
        assert refused == AllRoomsBusy()
        assert raised == "The Session cap is now 2.\n"
        assert isinstance(allowed, Starting)
        assert list(runpod.running) == ["gpu-1", "gpu-2"]

    def test_the_owner_lists_the_live_sessions_and_ends_any_one_which_ends_cleanly_with_a_receipt(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        gpus = session_gpus(runpod)
        gpus.answer(END_ASK, EndingAnswer())
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            progress(desk, started(desk, tmp_path))
            book_club = made(desk, signed_in(desk, SOMEONE), "Book club")
            progress(desk, started(desk, tmp_path, book_club.group, SOMEONE))
            step_minutes(desk, clock, 2)
            listed = run_sessions(tmp_path, runpod, gpus, "list")
            ending = run_sessions(tmp_path, runpod, gpus, "end", "2")
            # The session ends as asked, and RunPod deletes its GPU.
            asyncio.run(runpod.end("gpu-2"))
            step(desk, clock, 60)
            listed_once_ended = run_sessions(tmp_path, runpod, gpus, "list")
            shown = receipts(desk, signed_in(desk, SOMEONE))

        assert listed == (
            "The Session cap is 5.\n"
            "Session 1: Trial, hosted by owner@voicewell.test, started 1 Jan 2026 00:00 UTC.\n"
            "Session 2: Book club, hosted by sam@voicewell.test, started 1 Jan 2026 00:00 UTC.\n"
        )
        assert ending == "Asked session 2 to end. Its Receipt is made within a minute.\n"
        assert gpus.told_to_end == {"gpu-2"}
        assert listed_once_ended == (
            "The Session cap is 5.\nSession 1: Trial, hosted by owner@voicewell.test, started 1 Jan 2026 00:00 UTC.\n"
        )
        assert shown == (
            Receipt(
                date="Thu 1 Jan",
                computer="RTX A5000 · $0.60/hour",
                start_up="1 min",
                session="2 min",
                computer_cost="$0.03",
                tokens_in="0 · $0.10/M",
                tokens_out="0 · $0.50/M",
                translation_cost="$0.00",
                total="$0.03",
                credits_before="$5.00",
                credits_after="$4.97",
                out_of_credits=False,
            ),
        )
        assert list(runpod.running) == ["gpu-1"]

    def test_a_session_ended_by_the_owner_that_does_not_answer_has_its_gpu_ended(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        gpus = session_gpus(runpod)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            mark = started(desk, tmp_path)
            ending = run_sessions(tmp_path, runpod, gpus, "end", "1")
            step(desk, clock, 60)
            gone = progress(desk, mark)
            shown = receipts(desk, signed_in(desk, OWNER))

        assert ending == "Session 1 didn't answer, so its GPU was ended. Its Receipt is made within a minute.\n"
        assert runpod.ended == {"gpu-1": A5000}
        assert gone == SessionGone()
        assert len(shown) == 1

    def test_ending_a_session_not_live_ends_nothing_and_says_so(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        gpus = session_gpus(runpod)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            started(desk, tmp_path)
            with pytest.raises(SystemExit) as stopped:
                run_sessions(tmp_path, runpod, gpus, "end", "7")

        assert str(stopped.value) == "No session 7 is live. scripts/sessions list lists every live session."
        assert list(runpod.running) == ["gpu-1"]

    def test_two_live_sessions_and_their_charges_carry_on_across_a_front_desk_restart(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        gpus = session_gpus(runpod)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            owners = started(desk, tmp_path)
            book_club = made(desk, signed_in(desk, SOMEONE), "Book club")
            sams = started(desk, tmp_path, book_club.group, SOMEONE)
            step_minutes(desk, clock, 2)
        with a_front_desk(runpod, gpus, tmp_path) as restarted:
            step_minutes(restarted, clock, 2)
            ways_in = [progress(restarted, owners), progress(restarted, sams)]
            held = [credits_held(restarted, signed_in(restarted, account)) for account in (OWNER, SOMEONE)]

        assert ways_in == [WayIn(FIRST_ADDRESS, "host-pass-1"), WayIn(SECOND_ADDRESS, "host-pass-1")]
        # Minute 5 began at 4:00, for each.
        assert held == ["$4.95", "$4.95"]


# Why a Phone isn't let into a session's Group.
REFUSED = "Only someone in a session, or just after it ends, can join its Group."


class TestBecomingAMember:
    def test_a_guest_in_a_live_session_becomes_a_member_of_its_group_by_signing_in_and_finds_it_at_start(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            owner = signed_in(desk, OWNER)
            book_club = made(desk, owner, "Book club")
            progress(desk, started(desk, tmp_path, book_club.group))
            guest = signed_in(desk, SOMEONE)
            before = groups(desk, guest)
            became = BECOME_A_MEMBER.read(become_a_member(desk, guest, FIRST_ADDRESS, "invite-1").text)
            again = BECOME_A_MEMBER.read(become_a_member(desk, guest, FIRST_ADDRESS, "invite-1").text)
            guests = groups(desk, guest)
            owners = groups(desk, owner)

        assert before == Groups((), ())
        assert became == again == BecameAMember(book_club.group, "Book club")
        assert guests == Groups((book_club.group,), ("Book club",))
        # Every Member is equal: the maker is still one, beside the new Member.
        assert owners == Groups((TRIAL, book_club.group), ("Trial", "Book club"))

    def test_a_guest_joins_before_anyone_asked_whether_the_session_is_ready(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            started(desk, tmp_path)
            guest = signed_in(desk, SOMEONE)
            became = BECOME_A_MEMBER.read(become_a_member(desk, guest, FIRST_ADDRESS, "invite-1").text)

        assert became == BecameAMember(TRIAL, "Trial")

    def test_no_one_becomes_a_member_from_outside_the_session_with_another_invite_or_address(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            progress(desk, started(desk, tmp_path))
            guest = signed_in(desk, SOMEONE)
            refusals = [
                BECOME_A_MEMBER.read(become_a_member(desk, guest, FIRST_ADDRESS, "made-up-invite").text),
                BECOME_A_MEMBER.read(become_a_member(desk, guest, SECOND_ADDRESS, "invite-1").text),
                BECOME_A_MEMBER.read(become_a_member(desk, guest, FIRST_ADDRESS, "").text),
            ]
            signed_out = become_a_member(desk, None, FIRST_ADDRESS, "invite-1")
            guests = groups(desk, guest)

        assert set(refusals) == {MembershipRefused(REFUSED)}
        assert signed_out.status_code == 401
        assert guests == Groups((), ())

    def test_a_guest_can_still_become_a_member_for_half_an_hour_after_the_session_ends(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A4000], clock)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            progress(desk, started(desk, tmp_path))
            early, late = signed_in(desk, SOMEONE), signed_in(desk, SOMEONE_ELSE)
            # The session ends itself, and RunPod deletes its GPU.
            asyncio.run(runpod.end("gpu-1"))
            at_once = BECOME_A_MEMBER.read(become_a_member(desk, early, FIRST_ADDRESS, "invite-1").text)
            step_minutes(desk, clock, 29)
            made_up = BECOME_A_MEMBER.read(become_a_member(desk, late, FIRST_ADDRESS, "made-up-invite").text)
            step_minutes(desk, clock, 3)
            too_late = BECOME_A_MEMBER.read(become_a_member(desk, late, FIRST_ADDRESS, "invite-1").text)
            earlys, lates = groups(desk, early), groups(desk, late)

        assert at_once == BecameAMember(TRIAL, "Trial")
        assert made_up == too_late == MembershipRefused(REFUSED)
        assert earlys == Groups((TRIAL,), ("Trial",))
        assert lates == Groups((), ())


class TestSigningIn:
    def test_a_phone_signs_in_with_google_and_stays_signed_in_across_a_reload_and_a_restart(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        gpus = session_gpus(runpod)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            before = whether_signed_in(desk, "")
            mark = signed_in(desk, SOMEONE)
            after_a_reload = whether_signed_in(desk, mark)
        with a_front_desk(runpod, gpus, tmp_path) as restarted:
            after_a_restart = whether_signed_in(restarted, mark)

        assert before == SignedOut(GOOGLE_CLIENT_ID)
        assert after_a_reload == after_a_restart == SignedIn(mark, "Sam", "$0.00", None, (), (), ())

    def test_the_same_google_account_signing_in_again_finds_its_account_and_its_credits_start_from_either_phone(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            phones = [signed_in(desk, SOMEONE)]
            run_credits(tmp_path, "gift", SOMEONE.email, "1", "to start")
            phones.append(signed_in(desk, SOMEONE))
            book_club = made(desk, phones[0], "Book club").group
            answers = [START_SESSION.read(start_a_session(desk, mark, book_club).text) for mark in phones]

        assert phones[0] != phones[1]
        assert all(isinstance(answer, Starting) for answer in answers)
        assert runpod.running == {"gpu-1": A4000}

    def test_an_id_token_google_did_not_sign_for_voicewell_signs_nobody_in(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        other_client = FakeGoogleSignIn("another-client.apps.googleusercontent.test")
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            answers = [sign_in(desk, "made-up-token"), sign_in(desk, other_client.signed(OWNER))]

        assert answers == [SignedOut(GOOGLE_CLIENT_ID), SignedOut(GOOGLE_CLIENT_ID)]

    def test_signing_out_signs_out_only_that_phone_whose_mark_then_starts_nothing(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            leaving, staying = signed_in(desk, OWNER), signed_in(desk, OWNER)
            signed_out = sign_out(desk, leaving)
            states = [whether_signed_in(desk, leaving), whether_signed_in(desk, staying)]
            refused = START_SESSION.read(start_a_session(desk, leaving).text)

        assert signed_out == SignedOut(GOOGLE_CLIENT_ID)
        assert states == [SignedOut(GOOGLE_CLIENT_ID), SignedIn(staying, "Enoch", "$0.00", None, (), (), BREAKDOWNS)]
        assert refused == StartFailed("Sign in with Google to start a session.")
        assert runpod.running == {}


class TestGifts:
    def test_the_owner_lists_accounts_with_their_credits_gives_any_a_gift_with_a_note_and_its_phone_shows_it(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            signed_in(desk, OWNER)
            mark = signed_in(desk, SOMEONE)
            before = run_credits(tmp_path, "accounts")
            given = run_credits(tmp_path, "gift", SOMEONE.email, "$5", "for testing")
            run_credits(tmp_path, "gift", SOMEONE.email, "0.25", "a little more")
            after = run_credits(tmp_path, "accounts")
            shown = whether_signed_in(desk, mark)

        assert before == (
            "owner@voicewell.test (Enoch): $0.00 of Credits, $0.00 of them Gifts unspent.\n"
            "sam@voicewell.test (Sam): $0.00 of Credits, $0.00 of them Gifts unspent.\n"
        )
        assert given == "Gave sam@voicewell.test a Gift of $5.00. Their Credits are now $5.00.\n"
        assert after == (
            "owner@voicewell.test (Enoch): $0.00 of Credits, $0.00 of them Gifts unspent.\n"
            "sam@voicewell.test (Sam): $5.25 of Credits, $5.25 of them Gifts unspent.\n"
        )
        # Newest first.
        assert shown == SignedIn(
            mark,
            "Sam",
            "$5.25",
            None,
            ("1 Jan 2026: a Gift of $0.25, a little more", "1 Jan 2026: a Gift of $5.00, for testing"),
            (),
            (),
        )

    def test_the_owner_takes_back_gift_credits_only_up_to_what_is_unspent(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            mark = signed_in(desk, SOMEONE)
            run_credits(tmp_path, "gift", SOMEONE.email, "5", "for testing")
            some = run_credits(tmp_path, "take-back", SOMEONE.email, "2", "too much")
            all_left = run_credits(tmp_path, "take-back", SOMEONE.email, "8", "by mistake")
            shown = whether_signed_in(desk, mark)

        assert some == "Took back $2.00 of sam@voicewell.test's Gifts. Their Credits are now $3.00.\n"
        assert all_left == "Took back $3.00 of sam@voicewell.test's Gifts. Their Credits are now $0.00.\n"
        assert shown == SignedIn(
            mark,
            "Sam",
            "$0.00",
            None,
            (
                "1 Jan 2026: $3.00 of Gifts taken back, by mistake",
                "1 Jan 2026: $2.00 of Gifts taken back, too much",
                "1 Jan 2026: a Gift of $5.00, for testing",
            ),
            (),
            (),
        )


class TestBuyingCredits:
    def test_buy_shows_the_exact_breakdown_of_each_amount_before_opening_stripes_checkout_page_for_it(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        stripe = FakeStripe(test_mode=True)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path, stripe=stripe) as desk:
            mark = signed_in(desk, OWNER)
            shown = whether_signed_in(desk, mark)
            opened = BUY.read(buy(desk, mark, 1000).text)

        assert shown == SignedIn(mark, "Enoch", "$0.00", None, (), (), BREAKDOWNS)
        assert opened == CheckoutOpened("https://checkout.stripe.test/1")
        assert stripe.checkouts == {"https://checkout.stripe.test/1": (OWNER.id, 1000)}

    def test_with_test_keys_only_the_owners_account_sees_buy_and_with_live_keys_every_account_does(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        testing = FakeStripe(test_mode=True)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path, stripe=testing) as desk:
            mark = signed_in(desk, SOMEONE)
            while_testing = whether_signed_in(desk, mark)
            refused = buy(desk, mark, 1000)
        live = FakeStripe(test_mode=False)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path, stripe=live) as desk:
            once_live = whether_signed_in(desk, mark)
            opened = BUY.read(buy(desk, mark, 1000).text)

        assert while_testing == SignedIn(mark, "Sam", "$0.00", None, (), (), ())
        assert refused.status_code == 401
        assert testing.checkouts == {}
        assert once_live == SignedIn(mark, "Sam", "$0.00", None, (), (), BREAKDOWNS)
        assert opened == CheckoutOpened("https://checkout.stripe.test/1")

    def test_credits_are_added_once_per_payment_stripe_confirms_from_its_real_fee_less_the_cut_even_if_told_twice(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        stripe = FakeStripe(test_mode=False)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path, stripe=stripe) as desk:
            mark = signed_in(desk, SOMEONE)
            checkout = BUY.read(buy(desk, mark, 1000).text)
            assert isinstance(checkout, CheckoutOpened)
            # An international card: Stripe takes more than its standard fee.
            delivery = stripe.pay(checkout.address, 74)
            answers = [delivered(desk, *delivery), delivered(desk, *delivery)]
            shown = whether_signed_in(desk, mark)

        assert [answer.status_code for answer in answers] == [200, 200]
        assert shown == SignedIn(
            mark,
            "Sam",
            "$8.33",
            "$8.33",
            (
                "1 Jan 2026: bought $8.33 of Credits, paying $10.00, less Stripe's fee of $0.74 and Voicewell's Cut of $0.93",
            ),
            (),
            BREAKDOWNS,
        )

    def test_an_offer_buy_does_not_make_opens_no_checkout_page(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        stripe = FakeStripe(test_mode=True)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path, stripe=stripe) as desk:
            mark = signed_in(desk, OWNER)
            refused = [buy_offer(desk, mark, offer).status_code for offer in ("4", "-1", "1000", "")]

        assert refused == [401, 401, 401, 401]
        assert stripe.checkouts == {}

    def test_after_each_purchase_a_copy_of_the_front_desks_database_is_on_the_home_shelf(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        stripe = FakeStripe(test_mode=True)
        shelf = FakeHomeShelf(runpod.clock)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path, shelf, stripe) as desk:
            bought(desk, stripe, signed_in(desk, OWNER), 1000, 59)

        assert list(shelf.files) == ["front-desk/database.sqlite3"]
        assert shelf.files["front-desk/database.sqlite3"].startswith(b"SQLite format 3\x00")

    def test_a_delivery_stripe_did_not_sign_adds_no_credits(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        stripe = FakeStripe(test_mode=False)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path, stripe=stripe) as desk:
            mark = signed_in(desk, SOMEONE)
            checkout = BUY.read(buy(desk, mark, 1000).text)
            assert isinstance(checkout, CheckoutOpened)
            body, _signed = stripe.pay(checkout.address, 59)
            delivered(desk, body, {"Stripe-Signature": "made-up"})
            shown = whether_signed_in(desk, mark)

        assert shown == SignedIn(mark, "Sam", "$0.00", None, (), (), BREAKDOWNS)

    def test_buying_during_a_live_session_raises_the_hosts_credits_and_the_session_carries_on(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        stripe = FakeStripe(test_mode=True)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path, stripe=stripe) as desk:
            host = started(desk, tmp_path)
            owner = signed_in(desk, OWNER)
            bought(desk, stripe, owner, 1000, 59)
            shown = whether_signed_in(desk, owner)
            still = progress(desk, host)

        assert isinstance(shown, SignedIn)
        assert shown.credits == "$13.47"
        assert still == WayIn(FIRST_ADDRESS, "host-pass-1")
        assert runpod.running == {"gpu-1": A4000}


def step_minutes(desk: TestClient, clock: SteppedClock, minutes: int) -> None:
    """Moves `clock` on by `minutes`, a minute at a time, letting `desk` do what it waited for in each."""
    for _ in range(minutes):
        step(desk, clock, 60)


def receipts(desk: TestClient, mark: str) -> tuple[Receipt, ...]:
    """The Receipts the Phone signed in with `mark` is shown, newest first."""
    answer = whether_signed_in(desk, mark)
    assert isinstance(answer, SignedIn)
    return answer.receipts


def credits_held(desk: TestClient, mark: str) -> str:
    """The Credits the Phone signed in with `mark` is shown, in cents."""
    answer = whether_signed_in(desk, mark)
    assert isinstance(answer, SignedIn)
    return answer.credits


def money_state(gpus: FakeSessionGpus) -> tuple[int, bool]:
    """How many times the first session's Host's Phone was told its Credits run low, and whether it was told to end."""
    return gpus.warnings.get("gpu-1", 0), "gpu-1" in gpus.told_to_end


class TestChargingTheHost:
    def test_the_host_pays_runpods_hourly_price_for_each_minute_begun_start_up_apart_and_is_shown_the_receipt(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        gpus = session_gpus(runpod, ready=False)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            hosts = started(desk, tmp_path)
            owners = signed_in(desk, OWNER)
            step_minutes(desk, clock, 3)
            step(desk, clock, 30)
            # Ready 3 min 30 s after renting: 4 start-up minutes begun.
            made_ready(gpus)
            progress(desk, hosts)
            step(desk, clock, 30)
            step_minutes(desk, clock, 8)
            # At 12:00 the 13th minute has begun; then the session ends itself, and RunPod deletes its GPU.
            not_yet = session_receipt(desk, hosts)
            asyncio.run(runpod.end("gpu-1"))
            step(desk, clock, 60)
            hosts_receipt = session_receipt(desk, hosts)
            made_up = session_receipt(desk, "no-such-mark")
            shown = whether_signed_in(desk, owners)
            owners_view = run_credits(tmp_path, "receipts", OWNER.email)

        receipt = Receipt(
            date="Thu 1 Jan",
            computer="RTX A5000 · $0.60/hour",
            start_up="4 min",
            session="9 min",
            computer_cost="$0.13",
            tokens_in="0 · $0.10/M",
            tokens_out="0 · $0.50/M",
            translation_cost="$0.00",
            total="$0.13",
            credits_before="$5.00",
            credits_after="$4.87",
            out_of_credits=False,
        )
        assert shown == SignedIn(
            owners,
            "Enoch",
            "$4.87",
            None,
            (
                "1 Jan 2026: $0.09 for a session's minutes",
                "1 Jan 2026: $0.04 for a session's start-up",
                "1 Jan 2026: a Gift of $5.00, to start",
            ),
            (receipt,),
            BREAKDOWNS,
        )
        assert (not_yet, hosts_receipt, made_up) == (ReceiptNotYet(), ReceiptKept(receipt), ReceiptNotYet())
        assert owners_view == (
            "1 Jan 2026, NVIDIA RTX A5000 at $0.60 an hour\n"
            "Start-up: 4 minutes\n"
            "Session: 9 minutes\n"
            "GPU cost: $0.13\n"
            "Haiku input: 0 tokens at $0.10 per million\n"
            "Haiku output: 0 tokens at $0.50 per million\n"
            "Haiku cost: $0.00\n"
            "Total: $0.13\n"
            "Credits before: $5.00\n"
            "Credits after: $4.87\n\n"
        )

    def test_ending_a_session_during_start_up_stops_its_rental_and_its_receipt_charges_only_the_minutes_begun(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        with a_front_desk(runpod, session_gpus(runpod, ready=False), tmp_path) as desk:
            hosts = started(desk, tmp_path)
            # A Member who started it meanwhile joins as a Guest, and ends nothing.
            guests = starting(desk, signed_in(desk, OWNER), TRIAL)
            step_minutes(desk, clock, 2)
            step(desk, clock, 30)
            by_guest = end_start(desk, guests)
            by_nobody = end_start(desk, "no-such-mark")
            still_running = dict(runpod.running)
            ended = end_start(desk, hosts)
            # The session is watched each minute from renting, so its GPU is found gone as the third minute ends.
            step(desk, clock, 30)
            gone = progress(desk, hosts)
            shown = receipts(desk, signed_in(desk, OWNER))

        assert (by_guest, by_nobody) == (SessionGone(), SessionGone())
        assert still_running == {"gpu-1": A5000}
        assert ended == StartEnded()
        assert runpod.ended == {"gpu-1": A5000}
        assert runpod.running == {}
        assert gone == SessionGone()
        # Ended 2 min 30 s after renting: 3 minutes begun, all of them start-up, at 1 cent a minute.
        assert shown == (
            Receipt(
                date="Thu 1 Jan",
                computer="RTX A5000 · $0.60/hour",
                start_up="3 min",
                session="0 min",
                computer_cost="$0.03",
                tokens_in="0 · $0.10/M",
                tokens_out="0 · $0.50/M",
                translation_cost="$0.00",
                total="$0.03",
                credits_before="$5.00",
                credits_after="$4.97",
                out_of_credits=False,
            ),
        )

    def test_a_failed_start_is_charged_for_the_minutes_its_gpu_was_held(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        with a_front_desk(runpod, session_gpus(runpod, ready=False), tmp_path) as desk:
            started(desk, tmp_path)
            step_minutes(desk, clock, 11)
            shown = receipts(desk, signed_in(desk, OWNER))

        assert shown == (
            Receipt(
                date="Thu 1 Jan",
                computer="RTX A5000 · $0.60/hour",
                start_up="10 min",
                session="0 min",
                computer_cost="$0.10",
                tokens_in="0 · $0.10/M",
                tokens_out="0 · $0.50/M",
                translation_cost="$0.00",
                total="$0.10",
                credits_before="$5.00",
                credits_after="$4.90",
                out_of_credits=False,
            ),
        )

    def test_the_hosts_phone_is_warned_at_5_minutes_left_and_the_session_is_ended_when_the_next_is_not_covered(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        gpus = session_gpus(runpod)
        gpus.answer(CREDITS_LOW_ASK, CreditsLowAnswer())
        gpus.answer(END_ASK, EndingAnswer())
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            mark = signed_in(desk, OWNER)
            # Just enough to start: 10 minutes of GPU and Haiku's allowance.
            run_credits(tmp_path, "gift", OWNER.email, "0.20", "to try")
            answer = START_SESSION.read(start_a_session(desk, mark).text)
            assert isinstance(answer, Starting)
            progress(desk, answer.mark)
            # Minute 15 begins at 14:00, leaving 5 cents, 5 minutes' worth.
            step_minutes(desk, clock, 13)
            before_warning = money_state(gpus)
            step_minutes(desk, clock, 1)
            warned = money_state(gpus)
            # Minute 20 begins at 19:00, leaving nothing for the next.
            step_minutes(desk, clock, 4)
            before_the_end = money_state(gpus)
            step_minutes(desk, clock, 1)
            ended = money_state(gpus)
            # The session ends as asked, and RunPod deletes its GPU.
            asyncio.run(runpod.end("gpu-1"))
            step(desk, clock, 60)
            shown = receipts(desk, mark)

        assert before_warning == (0, False)
        assert warned == (1, False)
        assert before_the_end == (1, False)
        assert ended == (1, True)
        assert shown == (
            Receipt(
                date="Thu 1 Jan",
                computer="RTX A5000 · $0.60/hour",
                start_up="1 min",
                session="19 min",
                computer_cost="$0.20",
                tokens_in="0 · $0.10/M",
                tokens_out="0 · $0.50/M",
                translation_cost="$0.00",
                total="$0.20",
                credits_before="$0.20",
                credits_after="$0.00",
                out_of_credits=True,
            ),
        )

    def test_the_host_pays_haiku_at_anthropics_price_once_a_missed_minute_caught_up_and_the_receipt_shows_it(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        gpus = session_gpus(runpod)
        gpus.answer(HAIKU_USED_ASK, HaikuUsedAnswer(1_000_000, 200_000))
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            progress(desk, started(desk, tmp_path))
            mark = signed_in(desk, OWNER)
            # At 1:00, 2 GPU minutes begun and Haiku's 20 cents.
            step(desk, clock, 60)
            first = credits_held(desk, mark)
            # The session can't be reached at 2:00, then at 3:00 reports Haiku's totals, the missed minute's among them.
            gpus.stops_answering(HAIKU_USED_ASK)
            step(desk, clock, 60)
            missed = credits_held(desk, mark)
            gpus.answer(HAIKU_USED_ASK, HaikuUsedAnswer(3_000_000, 600_000))
            step(desk, clock, 60)
            caught_up = credits_held(desk, mark)
            # The session ends itself, and RunPod deletes its GPU; its totals are charged once however often asked.
            asyncio.run(runpod.end("gpu-1"))
            step(desk, clock, 60)
            shown = whether_signed_in(desk, mark)

        assert [first, missed, caught_up] == ["$4.78", "$4.77", "$4.36"]
        receipt = Receipt(
            date="Thu 1 Jan",
            computer="RTX A5000 · $0.60/hour",
            start_up="1 min",
            session="3 min",
            computer_cost="$0.04",
            tokens_in="3,000,000 · $0.10/M",
            tokens_out="600,000 · $0.50/M",
            translation_cost="$0.60",
            total="$0.64",
            credits_before="$5.00",
            credits_after="$4.36",
            out_of_credits=False,
        )
        assert shown == SignedIn(
            mark,
            "Enoch",
            "$4.36",
            None,
            (
                "1 Jan 2026: $0.60 for a session's translations by Haiku",
                "1 Jan 2026: $0.03 for a session's minutes",
                "1 Jan 2026: $0.01 for a session's start-up",
                "1 Jan 2026: a Gift of $5.00, to start",
            ),
            (receipt,),
            BREAKDOWNS,
        )

    def test_haikus_last_minute_may_take_credits_below_nothing_and_the_next_purchase_covers_that_first(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        stripe = FakeStripe(test_mode=True)
        gpus = session_gpus(runpod)
        gpus.answer(END_ASK, EndingAnswer())
        with a_front_desk(runpod, gpus, tmp_path, stripe=stripe) as desk:
            mark = signed_in(desk, OWNER)
            # Just enough to start: 10 minutes of GPU and Haiku's allowance.
            run_credits(tmp_path, "gift", OWNER.email, "0.20", "to try")
            answer = START_SESSION.read(start_a_session(desk, mark).text)
            assert isinstance(answer, Starting)
            progress(desk, answer.mark)
            # At 1:00 Haiku's 25 cents and 2 GPU minutes leave 7 cents short; the session is asked to end.
            gpus.answer(HAIKU_USED_ASK, HaikuUsedAnswer(1_000_000, 300_000))
            step(desk, clock, 60)
            short = credits_held(desk, mark)
            asyncio.run(runpod.end("gpu-1"))
            step(desk, clock, 60)
            bought(desk, stripe, mark, 1000, 59)
            after_buying = credits_held(desk, mark)

        assert money_state(gpus) == (0, True)
        assert short == "-$0.07"
        # $10.00 less Stripe's 59 cents and the 94-cent Cut buys 847 cents, 7 of them covering the shortfall.
        assert after_buying == "$8.40"

    def test_a_restart_charges_each_minute_once(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        gpus = session_gpus(runpod)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            progress(desk, started(desk, tmp_path))
            step_minutes(desk, clock, 2)
        with a_front_desk(runpod, gpus, tmp_path) as restarted:
            step_minutes(restarted, clock, 2)
            shown = whether_signed_in(restarted, signed_in(restarted, OWNER))

        # Minute 5 began at 4:00.
        assert isinstance(shown, SignedIn)
        assert shown.credits == "$4.95"


def refund(desk: TestClient, mark: str) -> RefundAnswer:
    """The Front desk's answer to a Phone signed in with `mark` tapping Refund."""
    return REFUND.read(desk.request(REFUND.method, REFUND.path, headers={SIGN_IN_HEADER: mark}).text)


class TestRefunds:
    def test_a_refund_returns_exactly_the_unused_bought_credits_newest_purchase_first_and_never_gifts(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        stripe = FakeStripe(test_mode=True)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path, stripe=stripe) as desk:
            mark = signed_in(desk, OWNER)
            run_credits(tmp_path, "gift", OWNER.email, "0.20", "to try")
            # $8.47 and then $4.10 bought.
            bought(desk, stripe, mark, 1000, 59)
            bought(desk, stripe, mark, 500, 45)
            answer = START_SESSION.read(start_a_session(desk, mark).text)
            assert isinstance(answer, Starting)
            progress(desk, answer.mark)
            # 30 minutes at 1 cent each: the $0.20 Gift first, then $0.10 of the oldest purchase.
            step_minutes(desk, clock, 29)
            asyncio.run(runpod.end("gpu-1"))
            step(desk, clock, 60)
            run_credits(tmp_path, "gift", OWNER.email, "1", "a little more")
            before = whether_signed_in(desk, mark)
            refunded = refund(desk, mark)
            shown = whether_signed_in(desk, mark)
            again = refund(desk, mark)

        # The Refund page says the amount before it is asked for.
        assert isinstance(before, SignedIn)
        assert before.refundable == "$12.47"
        assert refunded == Refunded("$12.47 is on its way back to the card you paid with. Gifts are never refunded.")
        assert stripe.refunds == {"pi_2": [410], "pi_1": [837]}
        assert isinstance(shown, SignedIn)
        assert shown.credits == "$1.00"
        assert shown.refundable is None
        assert shown.history[:2] == (
            "1 Jan 2026: $12.47 of bought Credits refunded to the card paid with",
            "1 Jan 2026: a Gift of $1.00, a little more",
        )
        assert again == Refunded("You have no unused bought Credits to refund. Gifts are never refunded.")

    def test_a_refund_asked_while_hosting_is_made_when_the_session_ends(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        stripe = FakeStripe(test_mode=True)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path, stripe=stripe) as desk:
            mark = signed_in(desk, OWNER)
            bought(desk, stripe, mark, 1000, 59)
            answer = START_SESSION.read(start_a_session(desk, mark).text)
            assert isinstance(answer, Starting)
            progress(desk, answer.mark)
            held = refund(desk, mark)
            while_hosting = dict(stripe.refunds)
            # The session ends after its first minute, and RunPod deletes its GPU.
            asyncio.run(runpod.end("gpu-1"))
            step(desk, clock, 60)
            shown = whether_signed_in(desk, mark)

        assert held == RefundHeld()
        assert while_hosting == {}
        assert stripe.refunds == {"pi_1": [846]}
        assert isinstance(shown, SignedIn)
        assert shown.credits == "$0.00"

    def test_only_a_signed_in_phone_may_ask_for_a_refund(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            response = desk.request(REFUND.method, REFUND.path, headers={SIGN_IN_HEADER: "made-up"})

        assert response.status_code == 401


def delete_account(desk: TestClient, mark: str) -> DeleteAccountAnswer:
    """The Front desk's answer to a Phone signed in with `mark` deleting its Account."""
    response = desk.request(DELETE_ACCOUNT.method, DELETE_ACCOUNT.path, headers={SIGN_IN_HEADER: mark})
    return DELETE_ACCOUNT.read(response.text)


class TestDeletingAnAccount:
    def test_deleting_refunds_unused_bought_credits_leaves_every_group_and_keeps_an_anonymous_money_record(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        stripe = FakeStripe(test_mode=True)
        voices = FakeHomeShelf(clock)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path, stripe=stripe, voices=voices) as desk:
            owner = signed_in(desk, OWNER)
            run_credits(tmp_path, "gift", OWNER.email, "0.20", "to try")
            # $8.47 bought.
            bought(desk, stripe, owner, 1000, 59)
            book_club = made(desk, owner, "Book club").group
            voices.files = {"trial/ann": b"Ann's voice", f"{book_club}/bob": b"Bob's voice"}
            answer = START_SESSION.read(start_a_session(desk, owner, book_club).text)
            assert isinstance(answer, Starting)
            progress(desk, answer.mark)
            guest = signed_in(desk, SOMEONE)
            become_a_member(desk, guest, FIRST_ADDRESS, "invite-1")
            # One minute at 1 cent, from the Gift; then the session ends itself, and RunPod deletes its GPU.
            asyncio.run(runpod.end("gpu-1"))
            step(desk, clock, 60)
            deleted = delete_account(desk, owner)
            after = whether_signed_in(desk, owner)
            guests = groups(desk, guest)
            listed = run_credits(tmp_path, "accounts")
            # Signing in with the same Google account again makes a new Account, with nothing of the old one.
            again = signed_in(desk, OWNER)
            shown_again = whether_signed_in(desk, again)
            groups_again = groups(desk, again)

        assert deleted == AccountDeleted()
        assert stripe.refunds == {"pi_1": [847]}
        assert after == SignedOut(GOOGLE_CLIENT_ID)
        # The Book club keeps its other Member and its voices; the trial Group had no other, so is gone with its voices.
        assert guests == Groups((book_club,), ("Book club",))
        assert voices.files == {f"{book_club}/bob": b"Bob's voice"}
        assert listed == (
            "sam@voicewell.test (Sam): $0.00 of Credits, $0.00 of them Gifts unspent.\n"
            "Deleted Accounts: $0.19 of Credits, $0.19 of them Gifts unspent.\n"
        )
        assert shown_again == SignedIn(again, "Enoch", "$0.00", None, (), (), BREAKDOWNS)
        assert groups_again == Groups((), ())

    def test_the_last_member_deleting_their_account_deletes_the_group_with_its_enrolled_voices(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        voices = FakeHomeShelf(runpod.clock)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path, voices=voices) as desk:
            sam = signed_in(desk, SOMEONE)
            choir = made(desk, sam, "Choir").group
            voices.files = {f"{choir}/ann": b"Ann's voice", f"{choir}/cat": b"Cat's voice", "trial/dan": b"Dan's"}
            deleted = delete_account(desk, sam)
            owners = groups(desk, signed_in(desk, OWNER))

        assert deleted == AccountDeleted()
        assert voices.files == {"trial/dan": b"Dan's"}
        assert owners == Groups((TRIAL,), ("Trial",))

    def test_deleting_while_hosting_waits_until_the_session_ends(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        stripe = FakeStripe(test_mode=True)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path, stripe=stripe) as desk:
            mark = signed_in(desk, OWNER)
            bought(desk, stripe, mark, 1000, 59)
            answer = START_SESSION.read(start_a_session(desk, mark).text)
            assert isinstance(answer, Starting)
            progress(desk, answer.mark)
            held = delete_account(desk, mark)
            while_hosting = whether_signed_in(desk, mark)
            refunds_while_hosting = dict(stripe.refunds)
            # The session ends after its first minute, and RunPod deletes its GPU.
            asyncio.run(runpod.end("gpu-1"))
            step(desk, clock, 60)
            after = whether_signed_in(desk, mark)

        assert held == DeletionHeld()
        assert isinstance(while_hosting, SignedIn)
        assert refunds_while_hosting == {}
        assert stripe.refunds == {"pi_1": [846]}
        assert after == SignedOut(GOOGLE_CLIENT_ID)

    def test_only_a_signed_in_phone_may_delete_its_account(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            response = desk.request(DELETE_ACCOUNT.method, DELETE_ACCOUNT.path, headers={SIGN_IN_HEADER: "made-up"})

        assert response.status_code == 401


class TestSessionAddresses:
    def test_each_session_is_reached_at_an_address_of_its_own_made_as_it_starts(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        gpus = session_gpus(runpod)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            before_any_session = dict(gpus.cloudflare.tunnels)
            first = progress(desk, started(desk, tmp_path))
            # The session ends itself, and RunPod deletes its GPU.
            asyncio.run(runpod.end("gpu-1"))
            second = progress(desk, started(desk, tmp_path))

        assert before_any_session == {}
        # Cloudflare's fake GPUs answer only at the address their own tunnel leads to.
        assert first == WayIn(FIRST_ADDRESS, "host-pass-1")
        assert second == WayIn(SECOND_ADDRESS, "host-pass-1")

    def test_within_a_minute_of_a_session_ending_its_tunnel_and_address_are_removed(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A4000], clock)
        gpus = session_gpus(runpod)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            progress(desk, started(desk, tmp_path))
            while_live = list(gpus.cloudflare.tunnels)
            # The session ends itself, and RunPod deletes its GPU.
            asyncio.run(runpod.end("gpu-1"))
            step(desk, clock, 60)

        assert while_live == ["session-1"]
        assert gpus.cloudflare.tunnels == {}

    def test_tunnels_left_behind_are_swept_up_when_the_front_desk_starts_at_each_start_and_hourly_but_no_live_ones(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A4000], clock)
        gpus = session_gpus(runpod)
        # Left behind by an earlier Front desk, as when it stopped between making a tunnel and noting it.
        asyncio.run(gpus.cloudflare.make_tunnel())
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            once_started = list(gpus.cloudflare.tunnels)
            asyncio.run(gpus.cloudflare.make_tunnel())
            progress(desk, started(desk, tmp_path))
            after_a_start = list(gpus.cloudflare.tunnels)
            asyncio.run(gpus.cloudflare.make_tunnel())
            step(desk, clock, 60 * 60)
            an_hour_on = list(gpus.cloudflare.tunnels)

        assert once_started == []
        assert after_a_start == ["session-3"]
        assert an_hour_on == ["session-3"]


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
            started(desk, tmp_path)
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


class TestEnrolledVoicesThroughTheFrontDesk:
    def test_a_session_reads_and_changes_only_its_own_groups_voices_each_change_made_only_if_unchanged_since_read(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        gpus = session_gpus(runpod)
        shelf = FakeHomeShelf(runpod.clock)
        shelf.files = {"trial/ann": b"Ann's voice", "trial/cat": b"Cat's voice", "another-group/bob": b"Bob's voice"}
        with a_front_desk(runpod, gpus, tmp_path, voices=shelf) as desk:
            started(desk, tmp_path, TRIAL)
            voices = voices_of(desk, gpus.shared_secrets["gpu-1"])
            read = voices.every()
            created = voices.create("dan", b"Dan's voice")
            refused = [
                voices.create("ann", b"another Ann's voice"),
                voices.replace("bob", b"Bob's voice changed", read["ann"].version),
            ]
            replaced = voices.replace("ann", b"Ann's voice again", read["ann"].version)
            # Read before Ann's voice was replaced, so changed since.
            stale = voices.replace("ann", b"Ann's voice once more", read["ann"].version)
            voices.delete("cat", read["cat"].version)
            assert created is not None
            voices.delete("dan", "a version never kept")

        assert sorted(read) == ["ann", "cat"]
        assert read["ann"].content == b"Ann's voice"
        assert refused == [None, None]
        assert replaced is not None
        assert stale is None
        assert shelf.files == {
            "trial/ann": b"Ann's voice again",
            "trial/dan": b"Dan's voice",
            "another-group/bob": b"Bob's voice",
        }

    def test_a_shared_secret_of_no_session_starting_or_live_reaches_no_voices(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        gpus = session_gpus(runpod)
        shelf = FakeHomeShelf(runpod.clock)
        shelf.files = {"trial/ann": b"Ann's voice"}
        with a_front_desk(runpod, gpus, tmp_path, voices=shelf) as desk:
            started(desk, tmp_path, TRIAL)
            shared_secret = gpus.shared_secrets["gpu-1"]
            with pytest.raises(HTTPStatusError):
                voices_of(desk, "made-up-secret").every()
            with pytest.raises(HTTPStatusError):
                voices_of(desk, "made-up-secret").create("bob", b"Bob's voice")
            # The session ends itself, and RunPod deletes its GPU.
            asyncio.run(runpod.end("gpu-1"))
            with pytest.raises(HTTPStatusError):
                voices_of(desk, shared_secret).every()
            with pytest.raises(HTTPStatusError):
                voices_of(desk, shared_secret).delete("ann", shelf.get("trial/ann").version)

        assert shelf.files == {"trial/ann": b"Ann's voice"}


class TestRestartingTheFrontDesk:
    def test_a_session_starting_when_the_front_desk_restarts_still_lets_its_host_back_in_gets_its_code_and_is_joined(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        gpus = session_gpus(runpod, ready=False)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            hosts = started(desk, tmp_path)
        with a_front_desk(runpod, gpus, tmp_path) as restarted:
            code = fetch_the_code(restarted, gpus.shared_secrets["gpu-1"])
            guests = started(restarted, tmp_path)
            made_ready(gpus)
            ways_in = [progress(restarted, hosts), progress(restarted, guests)]

        assert code.content == THE_CODE
        assert ways_in == [WayIn(FIRST_ADDRESS, "host-pass-1"), GuestWayIn(FIRST_ADDRESS, "invite-1")]
        assert runpod.running == {"gpu-1": A4000}

    def test_a_start_not_ready_10_minutes_after_renting_fails_and_its_gpu_is_deleted_across_a_restart(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A4000], clock)
        gpus = session_gpus(runpod, ready=False)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            hosts = started(desk, tmp_path)
            step(desk, clock, 4 * 60)
        with a_front_desk(runpod, gpus, tmp_path) as restarted:
            step(restarted, clock, 6 * 60 - 1)
            just_before = progress(restarted, hosts)
            step(restarted, clock, 1)
            at_it = progress(restarted, hosts)

        assert just_before == SettingUp(expected_seconds=180, elapsed_seconds=10 * 60 - 1)
        assert at_it == StartFailed("The GPU didn't get ready in 10 minutes.")
        assert runpod.ended == {"gpu-1": A4000}


class TestKeepingACopyOfTheDatabase:
    def test_within_a_minute_of_a_session_ending_a_copy_of_the_front_desks_database_is_on_the_home_shelf(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A4000], clock)
        shelf = FakeHomeShelf(clock)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path, shelf) as desk:
            progress(desk, started(desk, tmp_path))
            while_live = dict(shelf.files)
            # The session ends itself, and RunPod deletes its GPU.
            asyncio.run(runpod.end("gpu-1"))
            step(desk, clock, 60)

        assert while_live == {}
        assert list(shelf.files) == ["front-desk/database.sqlite3"]
        assert shelf.files["front-desk/database.sqlite3"].startswith(b"SQLite format 3\x00")


def run_gpus(runpod: FakeRunPod, *arguments: str) -> str:
    """What scripts/gpus prints, given `arguments`, renting from `runpod`."""
    return asyncio.run(gpus_command(list(arguments), runpod, runpod.clock))


class TestEndingAGpu:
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
