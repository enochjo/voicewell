"""The Front desk, from the outside: its web interface, and the owner's commands scripts/gpus, scripts/credits and
scripts/sessions. RunPod, a session's GPU, Google sign-in, the Home shelf and the clock are faked. Its database is
real, in a test's own folder."""

import asyncio
import re
import time
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from secrets import token_bytes
from unittest.mock import ANY  # noqa: TID251 - ANY fakes nothing: it stands for words no test pins
from urllib.parse import quote

import pytest
from httpx2 import HTTPStatusError, Response
from starlette.testclient import TestClient

from voicewell.front_desk.accounts.google_sign_in import GoogleAccount
from voicewell.front_desk.accounts.google_sign_in.fake import FakeGoogleSignIn
from voicewell.front_desk.credits.command import credits_command
from voicewell.front_desk.credits.stripe.fake import FakeStripe
from voicewell.front_desk.renting import Card
from voicewell.front_desk.renting.cloudflare.fake import FakeCloudflare
from voicewell.front_desk.renting.command import sessions_command
from voicewell.front_desk.renting.runpod import SESSION, GpuState, RentedFor
from voicewell.front_desk.renting.runpod.command import gpus_command
from voicewell.front_desk.renting.runpod.fake import FakeRunPod
from voicewell.front_desk.renting.session_gpus import CODE_PATH
from voicewell.front_desk.renting.session_gpus.fake import FakeSessionGpus
from voicewell.shared.anthropic import TokensUsed
from voicewell.shared.clock.stepped import SteppedClock
from voicewell.shared.front_desk_asks import (
    CREDITS_ASK,
    END_ASK,
    HAIKU_USED_ASK,
    HOST_PASS_ASK,
    INVITE_ASK,
    CreditsToldAnswer,
    EndingAnswer,
    HaikuUsedAnswer,
    HostPassAnswer,
    InviteAnswer,
    SessionReport,
)
from voicewell.shared.home_shelf.fake import FakeHomeShelf
from voicewell.shared.phone_link import (
    ACCOUNT,
    BECOME_A_MEMBER,
    BUY,
    BUY_OFFER_HEADER,
    DELETE_ACCOUNT,
    END_START,
    GOOGLE_ID_TOKEN_HEADER,
    GROUP_HEADER,
    GROUP_NAME_HEADER,
    GROUPS,
    INVITE_HEADER,
    MAKE_GROUP,
    MARK_HEADER,
    REFUND,
    SESSION_ADDRESS_HEADER,
    SESSION_RECEIPT,
    SIGN_IN,
    SIGN_IN_HEADER,
    SIGN_OUT,
    START_PROGRESS,
    START_SESSION,
    AllRoomsBusy,
    BecameAMember,
    BuyOffer,
    CheckoutOpened,
    EndSessionFirst,
    EndStartAnswer,
    GettingAGpu,
    GroupMade,
    Groups,
    GuestWayIn,
    MembershipRefused,
    Receipt,
    ReceiptAnswer,
    ReceiptKept,
    ReceiptNotYet,
    RefundOrDeleteAnswer,
    SessionGone,
    SessionJustEnded,
    SessionStart,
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
from voicewell.shared.voice_files import VoiceFiles, through_the_front_desk
from voicewell.startups.front_desk import STRIPE_PATH, FrontDesk, assembled, front_desk

RTX_2000_ADA = Card("NVIDIA RTX 2000 Ada Generation", Decimal("0.24"), 16, "NVIDIA")
A4000 = Card("NVIDIA RTX A4000", Decimal("0.25"), 16, "NVIDIA")
A4500 = Card("NVIDIA RTX A4500", Decimal("0.26"), 20, "NVIDIA")
L4 = Card("NVIDIA L4", Decimal("0.43"), 24, "NVIDIA")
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


def a_receipt(
    *,
    ended_at: str,
    start_up_minutes: int,
    start_up_cost: str,
    session_minutes: int,
    session_cost: str,
    total: str,
    credits_before: str,
    credits_after: str,
    group: str = "Trial",
    input_tokens: int = 0,
    output_tokens: int = 0,
    translation_cost: str = "$0.00",
    out_of_credits: bool = False,
) -> Receipt:
    """The Receipt of a session on an A5000, held for the trial Group unless told, rented at midnight on 1 January 2026
    and ended that day at `ended_at`, translating nothing unless told; every figure not here is the same for each."""
    return Receipt(
        group=group,
        started_at="2026-01-01T00:00:00+00:00",
        ended_at=f"2026-01-01T{ended_at}+00:00",
        graphics_card="RTX A5000",
        hourly_price="$0.60",
        start_up_minutes=start_up_minutes,
        start_up_cost=start_up_cost,
        session_minutes=session_minutes,
        session_cost=session_cost,
        translator="Haiku 5.5",
        input_tokens=input_tokens,
        input_price="$0.10",
        output_tokens=output_tokens,
        output_price="$0.50",
        translation_cost=translation_cost,
        total=total,
        credits_before=credits_before,
        credits_after=credits_after,
        out_of_credits=out_of_credits,
    )


def run_credits(folder: Path, *arguments: str) -> str:
    """What scripts/credits prints, given `arguments`, run on the Front desk's machine beside the Front desk whose
    database is in `folder`, on its own clock, which starts at midnight UTC on 1 January 2026."""
    runpod = FakeRunPod([], SteppedClock())
    desk = put_together_in(folder, runpod, FakeSessionGpus(runpod, FakeCloudflare()))
    return credits_command(list(arguments), desk.accounts, desk.credits)


def amounts(said: str) -> list[str]:
    """Every amount of money in `said`, words for a person, in the order said."""
    return re.findall(r"-?\$\d+\.\d\d", said)


def session_gpus(runpod: FakeRunPod, *, ready: bool = True) -> FakeSessionGpus:
    """Sessions' GPUs rented on `runpod`, each reached through its tunnel on a Cloudflare of their own. Each is `ready`
    from the start, or answers nothing until `made_ready`."""
    gpus = FakeSessionGpus(runpod, FakeCloudflare())
    if ready:
        made_ready(gpus)
    return gpus


def made_ready(gpus: FakeSessionGpus) -> None:
    """From now on, every session's GPU started on `gpus` answers as a ready one, with host-pass-1 and invite-1."""
    gpus.answer(HOST_PASS_ASK, HostPassAnswer("host-pass-1"))
    gpus.answer(INVITE_ASK, InviteAnswer("invite-1"))


def rent(runpod: FakeRunPod, card: Card, rented_for: RentedFor) -> None:
    """Has `runpod` rent a GPU on `card` for `rented_for` straight away, as by an earlier Front desk or Benchmark job."""
    asyncio.run(runpod.rent_to_run(card, rented_for, "start-up", {}, A_YEAR_ON))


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


def account_shown(
    mark: str,
    name: str,
    credits: str,
    *,
    refundable: str | None = None,
    receipts: tuple[Receipt, ...] = (),
    buy_offers: tuple[BuyOffer, ...] = (),
) -> SignedIn:
    """What a Phone signed in with `mark` as `name` is shown of an Account nothing was refunded to, with any terms."""
    return SignedIn(mark, name, credits, refundable, None, receipts, buy_offers, ANY)


# What Buy offers, in cents, and what each gets, at Stripe's standard US fee of 2.9% and 30 cents, less the 10% Cut.
BUY_AMOUNTS = (500, 1000, 2000, 5000)
BUY_OFFERS = (BuyOffer("$5", "$4.10"), BuyOffer("$10", "$8.47"), BuyOffer("$20", "$17.21"), BuyOffer("$50", "$43.43"))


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


def start_a_session(desk: TestClient, mark: str | None, group: str = TRIAL, start_mark: str | None = None) -> Response:
    """The Front desk's response to starting a session for `group` from a Phone signed in with `mark`, or signed out
    when None, sending `start_mark` for the start, or one of its own."""
    headers = {GROUP_HEADER: group, MARK_HEADER: a_start_mark() if start_mark is None else start_mark}
    if mark is not None:
        headers[SIGN_IN_HEADER] = mark
    return desk.request(START_SESSION.method, START_SESSION.path, headers=headers)


def a_start_mark() -> str:
    """A mark a Phone page makes for one start, as it makes it: 32 random bytes in base64."""
    return b64encode(token_bytes(32)).decode()


def gifted(desk: TestClient, folder: Path, account: GoogleAccount, amount: str = "5") -> str:
    """The sign-in mark of a Phone signed in as `account`, given a Gift of `amount` dollars."""
    mark = signed_in(desk, account)
    run_credits(folder, "gift", account.email, amount, "to start")
    return mark


def started(desk: TestClient, folder: Path, group: str = TRIAL, host: GoogleAccount = OWNER) -> str:
    """The mark a Phone keeps on starting a session for `group` signed in as `host`, given a $5.00 Gift first, as the
    Front desk keeping its database in `folder` answered it."""
    return start_answered(desk, folder, group, host).mark


def start_answered(desk: TestClient, folder: Path, group: str = TRIAL, host: GoogleAccount = OWNER) -> Starting:
    """The Front desk's answer to a Phone starting a session for `group` signed in as `host`, given a $5.00 Gift first,
    the Front desk keeping its database in `folder`."""
    answer = START_SESSION.read(start_a_session(desk, gifted(desk, folder, host), group).text)
    assert isinstance(answer, Starting)
    return answer


def host_let_in(answer: object) -> tuple[str, str]:
    """The Session address `answer` sends the Host's Phone to, and the Host pass it arrives with."""
    assert isinstance(answer, WayIn)
    return answer.session_address, answer.host_pass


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


# Haiku's tokens in a session that translated nothing.
NOTHING_TRANSLATED = TokensUsed(0, 0)


def reports_its_end(
    desk: TestClient,
    gpus: FakeSessionGpus,
    gpu: str,
    *,
    used: TokensUsed = NOTHING_TRANSLATED,
    seconds_ago: float = 0,
) -> Response:
    """The Front desk's response to the session on the GPU named `gpu` reporting that it ended `seconds_ago`, having
    used Haiku's tokens `used`."""
    return end_reported(desk, gpus.shared_secrets[gpu], used, seconds_ago)


def end_reported(desk: TestClient, shared_secret: str, used: TokensUsed, seconds_ago: float) -> Response:
    """The Front desk's response to a session's report of its end, carrying `shared_secret`."""
    report = SessionReport(used, timedelta(seconds=seconds_ago)).as_an_ask()
    headers = {"Authorization": f"Bearer {shared_secret}"} | dict(report.tells)
    return desk.request(report.method, report.path, headers=headers)


def end_start(desk: TestClient, mark: str, signed_in_with: str = "") -> EndStartAnswer:
    """The Front desk's answer to a Phone keeping `mark`, `signed_in_with` its sign-in mark if it still is, ending the
    session it started, as Cancel does."""
    headers = {MARK_HEADER: mark, SIGN_IN_HEADER: signed_in_with}
    response = desk.request(END_START.method, END_START.path, headers=headers)
    return END_START.read(response.text)


def progress(desk: TestClient, mark: str) -> StartProgress:
    """The Front desk's answer to a Phone asking how the start it keeps `mark` for is going."""
    response = desk.request(START_PROGRESS.method, START_PROGRESS.path, headers={MARK_HEADER: mark})
    return START_PROGRESS.read(response.text)


class TestStartingASession:
    def test_a_start_goes_from_getting_a_gpu_to_setting_up_to_the_hosts_way_in(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A4000], clock)
        gpus = session_gpus(runpod, ready=False)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            hosts = start_answered(desk, tmp_path)
            runpod.has_state("gpu-1", GpuState.STARTING)
            getting = progress(desk, hosts.mark)
            step(desk, clock, 50)
            runpod.has_state("gpu-1", GpuState.RUNNING)
            setting_up = progress(desk, hosts.mark)
            made_ready(gpus)
            ready = progress(desk, hosts.mark)

        # With no Receipt yet, a start-up is expected to take 3 minutes; each answer says how long this one has run, and
        # all a page opened again needs to show the start as its Host's, with the same Invite link.
        assert getting == GettingAGpu(180, 0, "Trial", True, FIRST_ADDRESS, hosts.invite)
        assert setting_up == SettingUp(180, 50, "Trial", True, FIRST_ADDRESS, hosts.invite)
        assert ready == WayIn(FIRST_ADDRESS, "host-pass-1", hosts.invite)

    def test_a_session_starts_on_the_cheapest_free_card_that_meets_the_card_rule_whatever_order_the_catalog_lists_them(
        self, tmp_path: Path
    ) -> None:
        # Listed dearest first.
        runpod = FakeRunPod([L4, A4500, A4000, RTX_2000_ADA], a_clock())
        runpod.has_free(RTX_2000_ADA, 0)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            started(desk, tmp_path)

        assert list(runpod.running.values()) == [A4000]

    def test_when_no_card_that_meets_the_card_rule_is_free_the_session_does_not_start_and_no_gpu_is_left_running(
        self, tmp_path: Path
    ) -> None:
        # One just over the price limit of $1 an hour, which includes its disk, is free, and still never rented.
        too_dear = Card("NVIDIA RTX PRO 5000 Blackwell", Decimal("1.0001"), 48, "NVIDIA")
        runpod = FakeRunPod([RTX_2000_ADA, A4000, too_dear], a_clock())
        runpod.has_free(RTX_2000_ADA, 0)
        runpod.has_free(A4000, 0)
        gpus = session_gpus(runpod)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            mark = gifted(desk, tmp_path, OWNER)
            answer = START_SESSION.read(start_a_session(desk, mark).text)

        # Answered at once, the start leaving no mark to follow.
        assert isinstance(answer, StartFailed)
        assert runpod.running == {}
        assert runpod.ended == {}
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
            at_it = [gpu.state for gpu in asyncio.run(runpod.rented())]
            step_minutes(desk, clock, 2)
            found_so = progress(desk, mark)

        assert host_let_in(just_before) == (FIRST_ADDRESS, "host-pass-1")
        assert at_it == [GpuState.STOPPED]
        assert found_so == SessionGone()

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

        assert host_let_in(hosts_way_in) == (FIRST_ADDRESS, "host-pass-1")
        assert guests_ways_in == [GuestWayIn(FIRST_ADDRESS, "invite-1"), GuestWayIn(FIRST_ADDRESS, "invite-1")]
        assert answered_as_host.hosting
        assert isinstance(answered_as_guest, Starting) and not answered_as_guest.hosting

    def test_the_first_answers_invite_lets_a_guest_follow_the_start_and_get_in(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        gpus = session_gpus(runpod, ready=False)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            hosts = start_answered(desk, tmp_path)
            # A Member starting it meanwhile is given the same, to invite with too.
            joined = START_SESSION.read(start_a_session(desk, signed_in(desk, OWNER)).text)
            runpod.has_state("gpu-1", GpuState.STARTING)
            getting = progress(desk, hosts.invite)
            runpod.has_state("gpu-1", GpuState.RUNNING)
            setting_up = progress(desk, hosts.invite)
            made_ready(gpus)
            ready = progress(desk, hosts.invite)
            # A link the Host's page made from the session's own invite, as one reopened once ready does, lets in too.
            from_the_sessions_invite = progress(desk, "invite-1")
            by_a_made_up_invite = progress(desk, "made-up-invite")
            end_start(desk, hosts.mark)
            reports_its_end(desk, gpus, "gpu-1")
            ended = progress(desk, hosts.invite)

        assert isinstance(joined, Starting)
        assert hosts.session_address == joined.session_address == FIRST_ADDRESS
        # The invite is never the Host mark, which is never shared.
        assert hosts.invite == joined.invite != hosts.mark
        assert getting == GettingAGpu(180, 0, "Trial", False, FIRST_ADDRESS, hosts.invite)
        assert setting_up == SettingUp(180, 0, "Trial", False, FIRST_ADDRESS, hosts.invite)
        # No one without the invite is told the Group's name, nor anyone once the session has ended.
        assert by_a_made_up_invite == SessionGone()
        assert ready == from_the_sessions_invite == GuestWayIn(FIRST_ADDRESS, "invite-1")
        assert ended == SessionJustEnded(FIRST_ADDRESS, "invite-1")

    def test_the_host_mark_gets_the_starting_phone_back_in_as_host_for_that_session_only(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        gpus = session_gpus(runpod)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            mark = started(desk, tmp_path)
            first = progress(desk, mark)
            after_a_reload = progress(desk, mark)
            # The session ends itself, and RunPod deletes its GPU.
            reports_its_end(desk, gpus, "gpu-1")
            asyncio.run(runpod.end("gpu-1"))
            started(desk, tmp_path)
            in_the_next_session = progress(desk, mark)
            made_up = progress(desk, "made-up-mark")

        assert first == after_a_reload
        assert host_let_in(first) == (FIRST_ADDRESS, "host-pass-1")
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

        # Each is told what it needs, then what it has.
        assert isinstance(with_nothing, StartFailed) and isinstance(a_cent_short, StartFailed)
        assert amounts(with_nothing.why) == ["$0.14", "$0.00"]
        assert amounts(a_cent_short.why) == ["$0.15", "$0.14"]
        assert refused_running == {}
        assert refused_tunnels == {}
        assert isinstance(with_enough, Starting)
        assert runpod.running == {"gpu-1": A4000}

    def test_a_start_from_a_phone_not_signed_in_is_refused_and_rents_no_gpu(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            answers = [START_SESSION.read(start_a_session(desk, mark).text) for mark in (None, "made-up-mark")]

        assert [type(answer) for answer in answers] == [StartFailed] * 2
        assert runpod.running == {}


def start_marked(desk: TestClient, sign_in_mark: str, start_mark: str, group: str = TRIAL) -> SessionStart:
    """The Front desk's answer to a Phone signed in with `sign_in_mark` sending `start_mark` for a start of `group`."""
    return START_SESSION.read(start_a_session(desk, sign_in_mark, group, start_mark).text)


class TestAStartWhoseAnswerIsLost:
    def test_the_mark_the_phone_sent_gets_it_back_in_as_host_and_never_starts_two(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            owner, mark = gifted(desk, tmp_path, OWNER), a_start_mark()
            start_a_session(desk, owner, start_mark=mark)
            way_in = progress(desk, mark)
            again = start_marked(desk, owner, mark)

        assert host_let_in(way_in) == (FIRST_ADDRESS, "host-pass-1")
        assert isinstance(again, Starting) and again.hosting and again.mark == mark
        assert list(runpod.started_with) == ["gpu-1"]

    def test_a_page_finds_or_cancels_its_start_while_the_gpu_is_still_being_rented(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A4000], clock)
        runpod.answers_renting_in(20)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk, ThreadPoolExecutor(3) as phones:
            owner, mark = gifted(desk, tmp_path, OWNER), a_start_mark()
            start = phones.submit(start_marked, desk, owner, mark)
            while not runpod.running:
                time.sleep(0.01)
            opened_again = phones.submit(progress, desk, mark)
            # Long enough for a wrong answer to come at once.
            wait([opened_again], timeout=0.3)
            cancelled = phones.submit(end_start, desk, mark)
            wait([cancelled], timeout=0.3)
            step(desk, clock, 20)
            answers = (start.result(10), opened_again.result(10), cancelled.result(10))
            step(desk, clock, 30)

        assert isinstance(answers[0], Starting)
        assert host_let_in(answers[1]) == (FIRST_ADDRESS, "host-pass-1")
        assert answers[2] == StartEnded()
        assert runpod.running == {}

    def test_no_mark_a_phone_sends_takes_over_or_ends_anothers_session(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            hosts = start_answered(desk, tmp_path)
            sams = gifted(desk, tmp_path, SOMEONE)
            sams_group = made(desk, sams, "Book club").group
            # Were the Host mark ever known, what an Invite link gives away, and a mark no page makes.
            as_the_host = start_marked(desk, sams, hosts.mark, sams_group)
            refused = [start_a_session(desk, sams, sams_group, mark).status_code for mark in (hosts.invite, "")]
            by_the_guests_mark = end_start(desk, hosts.invite)
            guests_way_in = progress(desk, hosts.invite)

        assert isinstance(as_the_host, StartFailed)
        assert refused == [401, 401]
        assert by_the_guests_mark == SessionGone()
        assert guests_way_in == GuestWayIn(FIRST_ADDRESS, "invite-1")
        assert runpod.running == {"gpu-1": A4000}


class TestEndingASession:
    def test_a_session_its_host_ends_has_time_to_save_its_voices_before_its_gpu_ends(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        gpus = session_gpus(runpod)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            hosts = started(desk, tmp_path)
            progress(desk, hosts)
            step_minutes(desk, clock, 5)
            # The first ask to end is lost.
            confirmed = end_start(desk, hosts)
            step(desk, clock, 0)
            gpus.answer(END_ASK, EndingAnswer())
            step(desk, clock, 10)
            told_to_end = set(gpus.told_to_end)
            page_opened_again = progress(desk, hosts)
            next_start = start_answered(desk, tmp_path)
            reports_its_end(desk, gpus, "gpu-1", used=TokensUsed(3_000_000, 0))
            at_once = session_receipt(desk, hosts)
            step(desk, clock, 20)
            saving = list(runpod.running)
            step(desk, clock, 10)
            later = session_receipt(desk, hosts)

        assert confirmed == StartEnded()
        assert told_to_end == {"gpu-1"}
        assert page_opened_again == SessionGone()
        # The Group's next session is a new one, which outlives the last one's GPU and address.
        assert next_start.hosting
        assert saving == ["gpu-1", "gpu-2"]
        assert list(runpod.running) == ["gpu-2"]
        assert list(gpus.cloudflare.tunnels) == ["session-2"]
        assert isinstance(at_once, ReceiptKept)
        assert (at_once.receipt.ended_at, at_once.receipt.input_tokens) == ("2026-01-01T00:05:10+00:00", 3_000_000)
        assert later == at_once

    @pytest.mark.parametrize("ended_by", ["its Host", "the owner"])
    def test_a_session_that_never_reports_its_end_is_paid_for_until_it_was_asked_to_end(
        self, tmp_path: Path, ended_by: str
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        gpus = session_gpus(runpod)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            hosts = started(desk, tmp_path)
            progress(desk, hosts)
            step_minutes(desk, clock, 5)
            if ended_by == "its Host":
                end_start(desk, hosts)
            else:
                run_sessions(tmp_path, runpod, gpus, "end", "1")
        with a_front_desk(runpod, gpus, tmp_path) as restarted:
            step(restarted, clock, 20)
            meanwhile = (session_receipt(restarted, hosts), list(runpod.running))
            step(restarted, clock, 10)
            receipt = session_receipt(restarted, hosts)
            held = credits_held(restarted, signed_in(restarted, OWNER))

        assert meanwhile == (ReceiptNotYet(), ["gpu-1"])
        assert receipt == ReceiptKept(
            a_receipt(
                ended_at="00:05:00",
                start_up_minutes=1,
                start_up_cost="$0.01",
                session_minutes=4,
                session_cost="$0.04",
                total="$0.05",
                credits_before="$5.00",
                credits_after="$4.95",
            )
        )
        assert held == "$4.95"
        assert runpod.running == {}

    def test_a_report_without_the_shared_secret_of_a_session_closes_no_bill(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            hosts = started(desk, tmp_path)
            refused = end_reported(desk, "made-up-secret", NOTHING_TRANSLATED, 0)
            receipt = session_receipt(desk, hosts)

        assert refused.status_code == 401
        assert receipt == ReceiptNotYet()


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
    return asyncio.run(sessions_command(list(arguments), desk.renting))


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
            # Sam's session ends itself at 2:00.
            reports_its_end(desk, gpus, "gpu-2")
            step(desk, clock, 60)
            held = [credits_held(desk, signed_in(desk, OWNER)), credits_held(desk, signed_in(desk, SOMEONE))]

        assert [host_let_in(way_in) for way_in in ways_in] == [
            (FIRST_ADDRESS, "host-pass-1"),
            (SECOND_ADDRESS, "host-pass-1"),
        ]
        assert gpus.shared_secrets["gpu-1"] != gpus.shared_secrets["gpu-2"]
        assert voices == [["ann"], []]
        # The owner's session is in its 4th minute; Sam's lasted 2.
        assert held == ["$4.96", "$4.98"]
        assert list(runpod.running) == ["gpu-1"]

    def test_a_start_past_the_session_cap_the_owner_set_is_refused_as_all_rooms_busy_and_charged_nothing(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        gpus = session_gpus(runpod)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            run_sessions(tmp_path, runpod, gpus, "cap", "1")
            started(desk, tmp_path)
            sams = signed_in(desk, SOMEONE)
            book_club = made(desk, sams, "Book club")
            run_credits(tmp_path, "gift", SOMEONE.email, "5", "to start")
            refused = START_SESSION.read(start_a_session(desk, sams, book_club.group).text)
            held = credits_held(desk, sams)
            refused_running, refused_tunnels = len(runpod.running), len(gpus.cloudflare.tunnels)
            run_sessions(tmp_path, runpod, gpus, "cap", "2")
            allowed = START_SESSION.read(start_a_session(desk, sams, book_club.group).text)

        assert refused == AllRoomsBusy()
        assert held == "$5.00"
        assert (refused_running, refused_tunnels) == (1, 1)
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
            run_sessions(tmp_path, runpod, gpus, "end", "2")
            # The session ends as asked, and reports it.
            reports_its_end(desk, gpus, "gpu-2")
            listed_once_ended = run_sessions(tmp_path, runpod, gpus, "list")
            shown = receipts(desk, signed_in(desk, SOMEONE))
            step(desk, clock, 30)

        cap, *sessions = listed.splitlines()
        assert "5" in cap
        for session, shows in zip(
            sessions, [("1", "Trial", OWNER.email), ("2", "Book club", SOMEONE.email)], strict=True
        ):
            assert all(each in session for each in (*shows, "1 Jan 2026 00:00 UTC")), session
        assert gpus.told_to_end == {"gpu-2"}
        assert listed_once_ended.splitlines() == [cap, sessions[0]]
        assert shown == (
            a_receipt(
                group="Book club",
                ended_at="00:02:00",
                start_up_minutes=1,
                start_up_cost="$0.01",
                session_minutes=1,
                session_cost="$0.01",
                total="$0.02",
                credits_before="$5.00",
                credits_after="$4.98",
            ),
        )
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

        assert [host_let_in(way_in) for way_in in ways_in] == [
            (FIRST_ADDRESS, "host-pass-1"),
            (SECOND_ADDRESS, "host-pass-1"),
        ]
        # Minute 5 began at 4:00, for each.
        assert held == ["$4.95", "$4.95"]


class TestBecomingAMember:
    def test_a_guest_in_a_live_session_becomes_a_member_of_its_group_by_signing_in_and_finds_it_at_start(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            owner = signed_in(desk, OWNER)
            book_club = made(desk, owner, "Book club")
            # No one has yet asked whether the session is ready.
            started(desk, tmp_path, book_club.group)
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

        assert {type(refusal) for refusal in refusals} == {MembershipRefused}
        assert signed_out.status_code == 401
        assert guests == Groups((), ())

    def test_a_guest_can_still_become_a_member_for_half_an_hour_after_the_session_ends(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A4000], clock)
        gpus = session_gpus(runpod)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            hosts = start_answered(desk, tmp_path)
            progress(desk, hosts.mark)
            early, late = signed_in(desk, SOMEONE), signed_in(desk, SOMEONE_ELSE)
            reports_its_end(desk, gpus, "gpu-1")
            # Opening the Invite link gives what becomes a Member.
            just_ended = progress(desk, hosts.invite)
            at_once = BECOME_A_MEMBER.read(become_a_member(desk, early, FIRST_ADDRESS, "invite-1").text)
            to_the_host = progress(desk, hosts.mark)
            step_minutes(desk, clock, 29)
            made_up = BECOME_A_MEMBER.read(become_a_member(desk, late, FIRST_ADDRESS, "made-up-invite").text)
            still = progress(desk, hosts.invite)
            step_minutes(desk, clock, 2)
            too_late = BECOME_A_MEMBER.read(become_a_member(desk, late, FIRST_ADDRESS, "invite-1").text)
            link_too_late = progress(desk, hosts.invite)
            earlys, lates = groups(desk, early), groups(desk, late)

        assert just_ended == still == SessionJustEnded(FIRST_ADDRESS, "invite-1")
        assert at_once == BecameAMember(TRIAL, "Trial")
        assert isinstance(made_up, MembershipRefused) and isinstance(too_late, MembershipRefused)
        assert to_the_host == link_too_late == SessionGone()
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
        assert after_a_reload == after_a_restart == account_shown(mark, "Sam", "$0.00")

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
        assert states == [
            SignedOut(GOOGLE_CLIENT_ID),
            account_shown(staying, "Enoch", "$0.00", buy_offers=BUY_OFFERS),
        ]
        assert isinstance(refused, StartFailed)
        assert runpod.running == {}


def listed_amounts(accounts: str) -> dict[str, list[str]]:
    """The amounts scripts/credits lists of each of `accounts`, by the first word it names it with."""
    return {line.split()[0]: amounts(line) for line in accounts.splitlines()}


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

        # Each Account's Credits, then how many of them are Gifts unspent.
        assert listed_amounts(before) == {OWNER.email: ["$0.00", "$0.00"], SOMEONE.email: ["$0.00", "$0.00"]}
        assert amounts(given) == ["$5.00", "$5.00"]
        assert listed_amounts(after) == {OWNER.email: ["$0.00", "$0.00"], SOMEONE.email: ["$5.25", "$5.25"]}
        assert shown == account_shown(mark, "Sam", "$5.25")

    def test_the_owner_takes_back_gift_credits_only_up_to_what_is_unspent(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            mark = signed_in(desk, SOMEONE)
            run_credits(tmp_path, "gift", SOMEONE.email, "5", "for testing")
            some = run_credits(tmp_path, "take-back", SOMEONE.email, "2", "too much")
            all_left = run_credits(tmp_path, "take-back", SOMEONE.email, "8", "by mistake")
            shown = whether_signed_in(desk, mark)

        # What was taken back, then what is left.
        assert amounts(some) == ["$2.00", "$3.00"]
        assert amounts(all_left) == ["$3.00", "$0.00"]
        assert shown == account_shown(mark, "Sam", "$0.00")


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

        assert shown == account_shown(mark, "Enoch", "$0.00", buy_offers=BUY_OFFERS)
        assert isinstance(shown, SignedIn)
        assert re.findall(r"\$?[\d.]*\d%?", shown.buy_terms) == ["2.9%", "$0.30", "10%"]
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

        assert while_testing == account_shown(mark, "Sam", "$0.00")
        assert refused.status_code == 401
        assert testing.checkouts == {}
        assert once_live == account_shown(mark, "Sam", "$0.00", buy_offers=BUY_OFFERS)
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
        assert shown == account_shown(mark, "Sam", "$8.33", refundable="$8.33", buy_offers=BUY_OFFERS)

    def test_an_offer_buy_does_not_make_opens_no_checkout_page(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        stripe = FakeStripe(test_mode=True)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path, stripe=stripe) as desk:
            mark = signed_in(desk, OWNER)
            refused = [buy_offer(desk, mark, offer).status_code for offer in ("4", "-1", "1000", "")]

        assert refused == [401, 401, 401, 401]
        assert stripe.checkouts == {}

    def test_each_purchase_counts_and_puts_a_copy_of_the_database_on_the_home_shelf_if_it_can(
        self, tmp_path: Path
    ) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        stripe = FakeStripe(test_mode=True)
        shelf = FakeHomeShelf(runpod.clock)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path, shelf, stripe) as desk:
            mark = signed_in(desk, OWNER)
            shelf.unreachable = True
            bought(desk, stripe, mark, 1000, 59)
            held_though_not_copied = credits_held(desk, mark)
            shelf.unreachable = False
            bought(desk, stripe, mark, 1000, 59)

        assert held_though_not_copied == "$8.47"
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

        assert shown == account_shown(mark, "Sam", "$0.00", buy_offers=BUY_OFFERS)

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
        assert host_let_in(still) == (FIRST_ADDRESS, "host-pass-1")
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


class TestChargingTheHost:
    def test_the_host_pays_for_each_minute_begun_and_is_shown_the_receipt(self, tmp_path: Path) -> None:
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
            # At 12:00 the 13th minute was charged, but the session ended 5 seconds before, as it now reports.
            not_yet = session_receipt(desk, hosts)
            reports_its_end(desk, gpus, "gpu-1", seconds_ago=5)
            hosts_receipt = session_receipt(desk, hosts)
            step_minutes(desk, clock, 2)
            made_up = session_receipt(desk, "no-such-mark")
            shown = whether_signed_in(desk, owners)
            owners_view = run_credits(tmp_path, "receipts", OWNER.email)

        receipt = a_receipt(
            ended_at="00:11:55",
            start_up_minutes=4,
            start_up_cost="$0.04",
            session_minutes=8,
            session_cost="$0.08",
            total="$0.12",
            credits_before="$5.00",
            credits_after="$4.88",
        )
        assert shown == account_shown(owners, "Enoch", "$4.88", receipts=(receipt,), buy_offers=BUY_OFFERS)
        assert (not_yet, hosts_receipt, made_up) == (ReceiptNotYet(), ReceiptKept(receipt), ReceiptNotYet())
        assert all(each in owners_view for each in ("1 Jan 2026", "NVIDIA RTX A5000", "4 minutes", "8 minutes"))
        # The GPU's price and cost, Haiku's two prices and its cost, the total, then the Credits before and after.
        assert amounts(owners_view) == ["$0.60", "$0.12", "$0.10", "$0.50", "$0.00", "$0.12", "$5.00", "$4.88"]

    def test_a_price_with_a_long_fraction_is_worded_to_the_cent_and_charged_exactly(self, tmp_path: Path) -> None:
        clock = a_clock()
        # RunPod's $0.57 an hour for the GPU, and its disk's month spread over its hours.
        long_priced = Card("NVIDIA RTX A5000", Decimal("0.5774404761904761904761904762"), 24, "NVIDIA")
        runpod = FakeRunPod([long_priced], clock)
        gpus = session_gpus(runpod)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            hosts = started(desk, tmp_path)
            progress(desk, hosts)
            step_minutes(desk, clock, 14)
            reports_its_end(desk, gpus, "gpu-1")
            hosts_receipt = session_receipt(desk, hosts)
            owners_view = run_credits(tmp_path, "receipts", OWNER.email)

        assert isinstance(hosts_receipt, ReceiptKept)
        receipt = hosts_receipt.receipt
        assert (receipt.graphics_card, receipt.hourly_price) == ("RTX A5000", "$0.58")
        assert amounts(owners_view)[0] == "$0.58"
        # 14 minutes at the exact price is 13.47 cents; at $0.58 an hour it would be 13.53, charged as 14.
        assert (receipt.start_up_minutes, receipt.session_minutes) == (1, 13)
        # The first minute is 0.96 cents, so the session's 13 are what is left of the 13 cents.
        assert (receipt.start_up_cost, receipt.session_cost) == ("$0.01", "$0.12")
        assert (receipt.total, receipt.credits_after) == ("$0.13", "$4.87")

    def test_ending_a_session_during_start_up_ends_its_gpu_and_charges_the_minutes_begun(self, tmp_path: Path) -> None:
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
            gone = progress(desk, hosts)
            at_once = session_receipt(desk, hosts)
            step_minutes(desk, clock, 2)
            shown = receipts(desk, signed_in(desk, OWNER))

        assert (by_guest, by_nobody) == (SessionGone(), SessionGone())
        assert still_running == {"gpu-1": A5000}
        assert ended == StartEnded()
        assert runpod.ended == {"gpu-1": A5000}
        assert runpod.running == {}
        assert gone == SessionGone()
        assert at_once == ReceiptKept(shown[0])
        # Ended 2 min 30 s after renting: 3 minutes begun, all of them start-up, at 1 cent a minute.
        assert shown == (
            a_receipt(
                ended_at="00:02:30",
                start_up_minutes=3,
                start_up_cost="$0.03",
                session_minutes=0,
                session_cost="$0.00",
                total="$0.03",
                credits_before="$5.00",
                credits_after="$4.97",
            ),
        )

    def test_the_session_is_told_each_minute_whether_credits_are_low_and_is_ended_when_the_next_is_not_covered(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        gpus = session_gpus(runpod)
        gpus.answer(CREDITS_ASK, CreditsToldAnswer())
        gpus.answer(END_ASK, EndingAnswer())
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            # Just enough to start: 10 minutes of GPU and Haiku's allowance.
            mark = gifted(desk, tmp_path, OWNER, "0.20")
            progress(desk, starting(desk, mark, TRIAL))

            def low_after(minutes: int) -> bool:
                step_minutes(desk, clock, minutes)
                return gpus.credits_low["gpu-1"]

            # Minute 15 begins at 14:00, leaving 5 cents, 5 minutes' worth.
            running_low = [low_after(13), low_after(1)]
            run_credits(tmp_path, "gift", OWNER.email, "0.05", "to carry on")
            # Minute 16 leaves 9 cents, and minute 20, begun at 19:00, 5 again.
            topped_up = [low_after(1), low_after(3), low_after(1)]
            # Minute 25 begins at 24:00, leaving nothing for the next.
            step_minutes(desk, clock, 4)
            ended_early = bool(gpus.told_to_end)
            step_minutes(desk, clock, 1)
            told_to_end = set(gpus.told_to_end)
            # The session ends as asked, a few seconds on, and reports it.
            step(desk, clock, 5)
            reports_its_end(desk, gpus, "gpu-1")
            shown = receipts(desk, mark)

        assert running_low == [False, True]
        assert topped_up == [False, False, True]
        assert not ended_early
        assert told_to_end == {"gpu-1"}
        assert shown == (
            a_receipt(
                ended_at="00:24:05",
                start_up_minutes=1,
                start_up_cost="$0.01",
                session_minutes=24,
                session_cost="$0.24",
                total="$0.25",
                credits_before="$0.20",
                credits_after="$0.00",
                out_of_credits=True,
            ),
        )

    def test_the_host_pays_for_haiku_once_even_when_the_session_misses_a_minute(self, tmp_path: Path) -> None:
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
            # Its last tokens come with its report, made twice as if its first answer were lost.
            for _ in range(2):
                reports_its_end(desk, gpus, "gpu-1", used=TokensUsed(4_000_000, 600_000))
            step_minutes(desk, clock, 2)
            shown = whether_signed_in(desk, mark)
            owners_view = run_credits(tmp_path, "receipts", OWNER.email)

        assert [first, missed, caught_up] == ["$4.78", "$4.77", "$4.36"]
        receipt = a_receipt(
            ended_at="00:03:00",
            start_up_minutes=1,
            start_up_cost="$0.01",
            session_minutes=2,
            session_cost="$0.02",
            input_tokens=4_000_000,
            output_tokens=600_000,
            translation_cost="$0.70",
            total="$0.73",
            credits_before="$5.00",
            credits_after="$4.27",
        )
        assert shown == account_shown(mark, "Enoch", "$4.27", receipts=(receipt,), buy_offers=BUY_OFFERS)
        # The tokens charged for are in the owner's list alone.
        assert "4,000,000" in owners_view and "600,000" in owners_view

    def test_haikus_last_minute_may_take_credits_below_nothing_and_the_next_purchase_covers_that_first(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        stripe = FakeStripe(test_mode=True)
        gpus = session_gpus(runpod)
        gpus.answer(END_ASK, EndingAnswer())
        with a_front_desk(runpod, gpus, tmp_path, stripe=stripe) as desk:
            # Just enough to start: 10 minutes of GPU and Haiku's allowance.
            mark = gifted(desk, tmp_path, OWNER, "0.20")
            progress(desk, starting(desk, mark, TRIAL))
            # At 1:00 Haiku's 25 cents and 2 GPU minutes leave 7 cents short; the session is asked to end.
            gpus.answer(HAIKU_USED_ASK, HaikuUsedAnswer(1_000_000, 300_000))
            step(desk, clock, 60)
            short = credits_held(desk, mark)
            asyncio.run(runpod.end("gpu-1"))
            step(desk, clock, 60)
            bought(desk, stripe, mark, 1000, 59)
            after_buying = credits_held(desk, mark)

        assert gpus.told_to_end == {"gpu-1"}
        assert short == "-$0.07"
        # It accepted to end at 1:00, so minute 2's cent goes back. $10.00 less Stripe's 59 cents and the 94-cent Cut buys
        # 847 cents, 6 of them covering what is still short.
        assert after_buying == "$8.41"

    def test_what_was_charged_after_the_end_goes_back_to_the_credits_it_came_from(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        gpus = session_gpus(runpod)
        stripe = FakeStripe(test_mode=True)
        with a_front_desk(runpod, gpus, tmp_path, stripe=stripe) as desk:
            mark = gifted(desk, tmp_path, OWNER, "0.20")
            # $8.47 bought.
            bought(desk, stripe, mark, 1000, 59)
            progress(desk, starting(desk, mark, TRIAL))
            # 22 minutes at 1 cent each: the $0.20 Gift, then $0.02 bought.
            step_minutes(desk, clock, 21)
            while_live = whether_signed_in(desk, mark)
            # It ended at 18:30, in its 19th minute, but its report only now gets through.
            reports_its_end(desk, gpus, "gpu-1", seconds_ago=150)
            shown = whether_signed_in(desk, mark)
            accounts = run_credits(tmp_path, "accounts")

        assert isinstance(while_live, SignedIn) and isinstance(shown, SignedIn)
        assert (while_live.credits, while_live.refundable) == ("$8.45", "$8.45")
        assert (shown.credits, shown.refundable) == ("$8.48", "$8.47")
        assert listed_amounts(accounts) == {OWNER.email: ["$8.48", "$0.01"]}


class TestWhenACallFailsAroundASessionsEnd:
    def test_a_session_runs_on_and_is_charged_for_while_runpod_is_out_of_reach(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        gpus = session_gpus(runpod)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            hosts = started(desk, tmp_path)
            progress(desk, hosts)
            # The session itself still answers.
            gpus.answer(HAIKU_USED_ASK, HaikuUsedAnswer(0, 0))
            runpod.unreachable = True
            step_minutes(desk, clock, 10)
            while_unreachable = (host_let_in(progress(desk, hosts)), credits_held(desk, signed_in(desk, OWNER)))
            reports_its_end(desk, gpus, "gpu-1")
            at_once = session_receipt(desk, hosts)

        # Minute 11 began at 10:00, at 1 cent each.
        assert while_unreachable == ((FIRST_ADDRESS, "host-pass-1"), "$4.89")
        assert at_once == ReceiptKept(
            a_receipt(
                ended_at="00:10:00",
                start_up_minutes=1,
                start_up_cost="$0.01",
                session_minutes=9,
                session_cost="$0.09",
                total="$0.10",
                credits_before="$5.00",
                credits_after="$4.90",
            )
        )

    def test_a_session_runpod_leaves_out_runs_on_if_seen_again_or_still_answering(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        gpus = session_gpus(runpod, ready=False)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            hosts = started(desk, tmp_path)
            # Not ready, it can't answer for itself, but is seen again a minute later.
            runpod.lists_none = True
            step_minutes(desk, clock, 1)
            runpod.lists_none = False
            step_minutes(desk, clock, 1)
            made_ready(gpus)
            gpus.answer(HAIKU_USED_ASK, HaikuUsedAnswer(0, 0))
            progress(desk, hosts)
            runpod.lists_none = True
            step_minutes(desk, clock, 3)
            way_in = progress(desk, hosts)
            held = credits_held(desk, signed_in(desk, OWNER))

        assert host_let_in(way_in) == (FIRST_ADDRESS, "host-pass-1")
        # Minute 6 began at 5:00.
        assert held == "$4.94"
        assert list(runpod.running) == ["gpu-1"]

    def test_a_session_whose_gpu_goes_without_a_report_is_paid_for_until_last_seen(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            hosts = started(desk, tmp_path)
            progress(desk, hosts)
            step_minutes(desk, clock, 5)
            asyncio.run(runpod.end("gpu-1"))
            step_minutes(desk, clock, 2)
            gone = progress(desk, hosts)
            receipt = session_receipt(desk, hosts)
            again = start_answered(desk, tmp_path)

        assert gone == SessionGone()
        assert isinstance(receipt, ReceiptKept)
        assert (receipt.receipt.ended_at, receipt.receipt.total) == ("2026-01-01T00:05:00+00:00", "$0.05")
        assert again.hosting

    def test_a_gpu_runpod_fails_to_end_is_tried_until_it_ends_and_costs_its_host_nothing(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        gpus = session_gpus(runpod, ready=False)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            hosts = started(desk, tmp_path)
            step_minutes(desk, clock, 3)
            runpod.unreachable = True
            end_start(desk, hosts)
            at_once = session_receipt(desk, hosts)
            step_minutes(desk, clock, 5)
        with a_front_desk(runpod, gpus, tmp_path) as restarted:
            step_minutes(restarted, clock, 5)
            still_running = list(runpod.running)
            runpod.unreachable = False
            step(restarted, clock, 60)
            later = session_receipt(restarted, hosts)
            held = credits_held(restarted, signed_in(restarted, OWNER))

        assert isinstance(at_once, ReceiptKept)
        assert still_running == ["gpu-1"]
        assert runpod.running == {}
        assert gpus.cloudflare.tunnels == {}
        assert later == at_once
        assert held == at_once.receipt.credits_after == "$4.97"


def refund(desk: TestClient, mark: str) -> RefundOrDeleteAnswer:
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
            mark = gifted(desk, tmp_path, OWNER, "0.20")
            # $8.47 and then $4.10 bought.
            bought(desk, stripe, mark, 1000, 59)
            bought(desk, stripe, mark, 500, 45)
            progress(desk, starting(desk, mark, TRIAL))
            # 30 minutes at 1 cent each: the $0.20 Gift first, then $0.10 of the oldest purchase.
            step_minutes(desk, clock, 30)
            asyncio.run(runpod.end("gpu-1"))
            step_minutes(desk, clock, 2)
            run_credits(tmp_path, "gift", OWNER.email, "1", "a little more")
            before = whether_signed_in(desk, mark)
            refunded = refund(desk, mark)
            again = refund(desk, mark)
            shown = whether_signed_in(desk, mark)

        # The Refund page says the amount before it is asked for.
        assert isinstance(before, SignedIn)
        assert before.refundable == "$12.47"
        assert stripe.refunds == {"pi_2": [410], "pi_1": [837]}
        assert isinstance(refunded, SignedIn)
        assert (refunded.credits, refunded.refundable, refunded.refunded) == ("$1.00", None, "$12.47")
        assert again == shown == refunded

    def test_a_host_is_refunded_only_after_the_session_ends_and_deleted_only_after_its_gpu_goes(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        gpus = session_gpus(runpod)
        stripe = FakeStripe(test_mode=True)
        with a_front_desk(runpod, gpus, tmp_path, stripe=stripe) as desk:
            mark = signed_in(desk, OWNER)
            bought(desk, stripe, mark, 1000, 59)
            progress(desk, starting(desk, mark, TRIAL))
            while_hosting = [refund(desk, mark), delete_account(desk, mark)]
            refunds_while_hosting = dict(stripe.refunds)
            reports_its_end(desk, gpus, "gpu-1")
            refunded = refund(desk, mark)
            # Its session may still be saving voices.
            as_it_closes_down = delete_account(desk, mark)
            step_minutes(desk, clock, 2)
            deleted = delete_account(desk, mark)

        assert while_hosting == [EndSessionFirst(), EndSessionFirst()]
        assert refunds_while_hosting == {}
        assert isinstance(refunded, SignedIn)
        assert refunded.refunded == "$8.46"
        assert as_it_closes_down == EndSessionFirst()
        assert deleted == SignedOut(GOOGLE_CLIENT_ID)
        assert stripe.refunds == {"pi_1": [846]}

    @pytest.mark.parametrize("failing", ["Stripe refunds, but its answer is lost", "Stripe can't be reached"])
    @pytest.mark.parametrize("asked", ["a refund", "a deletion"])
    def test_credits_asked_back_are_refunded_exactly_once_though_stripe_fails(
        self, tmp_path: Path, failing: str, asked: str
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        stripe = FakeStripe(test_mode=True)
        with a_front_desk(runpod, session_gpus(runpod), tmp_path, stripe=stripe) as desk:
            mark = signed_in(desk, OWNER)
            bought(desk, stripe, mark, 1000, 59)
            stripe.unreachable = failing == "Stripe can't be reached"
            stripe.loses_answers = not stripe.unreachable
            answer = refund(desk, mark) if asked == "a refund" else delete_account(desk, mark)
            waiting = run_credits(tmp_path, "accounts")
            stripe.unreachable = stripe.loses_answers = False
            step(desk, clock, 60 * 60)
            # Answered only once the Front desk has done what the step woke.
            whether_signed_in(desk, mark)
            settled = run_credits(tmp_path, "accounts")

        if asked == "a refund":
            assert isinstance(answer, SignedIn)
            assert (answer.credits, answer.refundable, answer.refunded) == ("$0.00", None, "$8.47")
        else:
            assert answer == SignedOut(GOOGLE_CLIENT_ID)
        # The owner sees what waits on Stripe, by the payment Stripe knows it by, below whose it is, until it is made.
        whose, waits = waiting.splitlines()
        assert ("Deleted Accounts" if asked == "a deletion" else OWNER.email) in whose
        assert amounts(whose) == ["$0.00", "$0.00"]
        assert amounts(waits) == ["$8.47"] and "pi_1" in waits and "1 Jan 2026" in waits
        assert settled.splitlines() == [whose]
        assert stripe.refunds == {"pi_1": [847]}

    def test_only_a_signed_in_phone_may_ask_for_a_refund(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            response = desk.request(REFUND.method, REFUND.path, headers={SIGN_IN_HEADER: "made-up"})

        assert response.status_code == 401


def delete_account(desk: TestClient, mark: str) -> RefundOrDeleteAnswer:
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
            owner = gifted(desk, tmp_path, OWNER, "0.20")
            # $8.47 bought.
            bought(desk, stripe, owner, 1000, 59)
            book_club = made(desk, owner, "Book club").group
            voices.files = {"trial/ann": b"Ann's voice", f"{book_club}/bob": b"Bob's voice"}
            progress(desk, starting(desk, owner, book_club))
            guest = signed_in(desk, SOMEONE)
            become_a_member(desk, guest, FIRST_ADDRESS, "invite-1")
            # One minute at 1 cent, from the Gift; then the session ends itself, and RunPod deletes its GPU.
            asyncio.run(runpod.end("gpu-1"))
            step_minutes(desk, clock, 2)
            deleted = delete_account(desk, owner)
            after = whether_signed_in(desk, owner)
            guests = groups(desk, guest)
            listed = run_credits(tmp_path, "accounts")
            # Signing in with the same Google account again makes a new Account, with nothing of the old one.
            again = signed_in(desk, OWNER)
            shown_again = whether_signed_in(desk, again)
            groups_again = groups(desk, again)

        assert deleted == after == SignedOut(GOOGLE_CLIENT_ID)
        assert stripe.refunds == {"pi_1": [847]}
        # The Book club keeps its other Member and its voices; the trial Group had no other, so is gone with its voices.
        assert guests == Groups((book_club,), ("Book club",))
        assert voices.files == {f"{book_club}/bob": b"Bob's voice"}
        assert listed_amounts(listed) == {SOMEONE.email: ["$0.00", "$0.00"], "Deleted": ["$0.19", "$0.19"]}
        assert shown_again == account_shown(again, "Enoch", "$0.00", buy_offers=BUY_OFFERS)
        assert groups_again == Groups((), ())

    def test_only_a_signed_in_phone_may_delete_its_account(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], a_clock())
        with a_front_desk(runpod, session_gpus(runpod), tmp_path) as desk:
            response = desk.request(DELETE_ACCOUNT.method, DELETE_ACCOUNT.path, headers={SIGN_IN_HEADER: "made-up"})

        assert response.status_code == 401


class TestSweepingUp:
    def test_a_gpu_and_a_tunnel_no_session_has_are_gone_within_the_hour(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A4000, L4], clock)
        gpus = session_gpus(runpod)

        # Left by a Front desk that stopped between renting a GPU and making a tunnel and noting them.
        rent(runpod, L4, SESSION)
        asyncio.run(gpus.cloudflare.make_tunnel())
        runpod.unreachable = True
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            runpod.unreachable = False
            started(desk, tmp_path)
            step(desk, clock, 60 * 60)

        # The live session keeps its own.
        assert list(runpod.running) == ["gpu-2"]
        assert list(gpus.cloudflare.tunnels) == ["session-2"]


def fetch_the_code(desk: TestClient, shared_secret: str | None) -> Response:
    """The Front desk's response to a session's GPU fetching its code, carrying `shared_secret`, or none when None."""
    headers = {} if shared_secret is None else {"Authorization": f"Bearer {shared_secret}"}
    return desk.get(CODE_PATH, headers=headers)


class TestHandingOutTheCode:
    def test_the_code_is_handed_out_only_with_the_shared_secret_of_the_session_starting_or_live(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A4000], clock)
        gpus = session_gpus(runpod, ready=False)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            before_any_session = fetch_the_code(desk, "made-up-secret")
            hosts = started(desk, tmp_path)
            shared_secret = gpus.shared_secrets["gpu-1"]
            while_starting = fetch_the_code(desk, shared_secret)
            refused = [fetch_the_code(desk, None), fetch_the_code(desk, "made-up-secret")]
            made_ready(gpus)
            once_live = fetch_the_code(desk, shared_secret)
            progress(desk, hosts)
            # The session ends itself, and RunPod deletes its GPU.
            reports_its_end(desk, gpus, "gpu-1")
            asyncio.run(runpod.end("gpu-1"))
            step(desk, clock, 60)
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

    def test_a_shared_secret_reaches_its_groups_voices_only_until_its_sessions_gpu_is_gone(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A4000], clock)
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
            # A name given just before the end is still saved once the session has reported it.
            reports_its_end(desk, gpus, "gpu-1")
            voices_of(desk, shared_secret).create("cat", b"Cat's voice")
            step(desk, clock, 30)
            with pytest.raises(HTTPStatusError):
                voices_of(desk, shared_secret).every()
            with pytest.raises(HTTPStatusError):
                voices_of(desk, shared_secret).delete("ann", shelf.get("trial/ann").version)

        assert shelf.files == {"trial/ann": b"Ann's voice", "trial/cat": b"Cat's voice"}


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
            hosts_way_in, guests_way_in = progress(restarted, hosts), progress(restarted, guests)

        assert code.content == THE_CODE
        assert host_let_in(hosts_way_in) == (FIRST_ADDRESS, "host-pass-1")
        assert guests_way_in == GuestWayIn(FIRST_ADDRESS, "invite-1")
        assert runpod.running == {"gpu-1": A4000}

    def test_a_start_not_ready_in_10_minutes_fails_is_charged_for_them_and_loses_its_gpu(self, tmp_path: Path) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        gpus = session_gpus(runpod, ready=False)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            hosts = start_answered(desk, tmp_path)
            step(desk, clock, 4 * 60)
        with a_front_desk(runpod, gpus, tmp_path) as restarted:
            step(restarted, clock, 5 * 60)
            just_before = progress(restarted, hosts.mark)
            step(restarted, clock, 60)
            at_it = progress(restarted, hosts.mark)
            step(restarted, clock, 30)
            receipt = session_receipt(restarted, hosts.mark)

        assert just_before == SettingUp(180, 9 * 60, "Trial", True, FIRST_ADDRESS, hosts.invite)
        assert isinstance(at_it, StartFailed)
        assert receipt == ReceiptKept(
            a_receipt(
                ended_at="00:10:00",
                start_up_minutes=10,
                start_up_cost="$0.10",
                session_minutes=0,
                session_cost="$0.00",
                total="$0.10",
                credits_before="$5.00",
                credits_after="$4.90",
            )
        )
        assert runpod.ended == {"gpu-1": A5000}
        assert runpod.running == {}
        assert gpus.cloudflare.tunnels == {}

    def test_the_log_of_a_gpu_whose_start_crashed_is_kept_for_the_owner_and_a_ready_sessions_is_not(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A5000], clock)
        gpus = session_gpus(runpod, ready=False)
        with a_front_desk(runpod, gpus, tmp_path) as desk:
            started(desk, tmp_path)
            step(desk, clock, 60)
            # RunPod deletes the GPU, and its log with it.
            runpod.exits("gpu-1")
            step_minutes(desk, clock, 4)
            book_club = made(desk, signed_in(desk, SOMEONE), "Book club")
            second = started(desk, tmp_path, book_club.group, SOMEONE)
            step(desk, clock, 60)
            while_starting = run_sessions(tmp_path, runpod, gpus, "log")
            made_ready(gpus)
            progress(desk, second)
            newest = run_sessions(tmp_path, runpod, gpus, "log")
            with pytest.raises(SystemExit):
                run_sessions(tmp_path, runpod, gpus, "log", "2")

        assert "Session 2: Book club" in while_starting
        assert "Container: gpu-2 is up" in while_starting
        assert "Session 1: Trial, on an NVIDIA RTX A5000" in newest
        assert "Container: gpu-1 is up" in newest


class TestKeepingACopyOfTheDatabase:
    def test_within_a_minute_of_a_session_ending_a_copy_of_the_front_desks_database_is_on_the_home_shelf(
        self, tmp_path: Path
    ) -> None:
        clock = a_clock()
        runpod = FakeRunPod([A4000], clock)
        gpus = session_gpus(runpod)
        shelf = FakeHomeShelf(clock)
        with a_front_desk(runpod, gpus, tmp_path, shelf) as desk:
            progress(desk, started(desk, tmp_path))
            while_live = dict(shelf.files)
            # The session ends itself, and RunPod deletes its GPU.
            reports_its_end(desk, gpus, "gpu-1")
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

        assert "gpu-1" in str(stopped.value)
        assert runpod.running == {"gpu-1": A4000}
