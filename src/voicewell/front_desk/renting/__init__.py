"""Renting: starting a session's GPU on RunPod and bringing Phones into its session, charging its Host, and ending it;
and, through its Card picker, renting a GPU to make the Benchmark's Stored model outputs."""

import asyncio
import hmac
import logging
import secrets
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta

from voicewell.front_desk.accounts import Accounts
from voicewell.front_desk.credits import DELETED, Credits
from voicewell.front_desk.database import FrontDeskDatabase
from voicewell.front_desk.renting.card_picker import LONGEST_RUN, CardPicker
from voicewell.front_desk.renting.cloudflare import Cloudflare
from voicewell.front_desk.renting.rentals import Rentals
from voicewell.front_desk.renting.runpod import Card, GpuState, RunPod
from voicewell.front_desk.renting.session_gpus import SessionGpus
from voicewell.front_desk.renting.session_notes import Note, SessionNotes
from voicewell.front_desk.renting.session_watch import SessionWatch
from voicewell.shared.clock import Clock
from voicewell.shared.front_desk_asks import END_ASK, HOST_PASS_ASK, SessionReport, carries
from voicewell.shared.phone_link import (
    AllRoomsBusy,
    EndSessionFirst,
    EndStartAnswer,
    GettingAGpu,
    GuestWayIn,
    ReceiptAnswer,
    ReceiptKept,
    ReceiptNotYet,
    RefundOrDeleteAnswer,
    SessionGone,
    SessionJustEnded,
    SessionStart,
    SettingUp,
    StartEnded,
    StartFailed,
    Starting,
    StartProgress,
    WayIn,
)

__all__ = ["Card", "CardPicker", "LONGEST_RUN", "Renting"]

log = logging.getLogger(__name__)

# How often what was left on RunPod and Cloudflare is swept up. An unmeasured starting value.
SWEEP_EVERY = timedelta(hours=1)
# The most sessions starting or live at once until the owner sets another, so a bug can't run up many GPUs on the
# owner's RunPod bill before anyone notices. An unmeasured starting value.
SESSION_CAP = 5


@dataclass(frozen=True)
class LiveSession:
    """A session starting or live, as the owner is shown it: its number, its Group's name and its Host's email."""

    number: int
    group: str
    host: str
    started_at: datetime


@dataclass(frozen=True)
class FailedStart:
    """A session not ready when last looked at, as the owner is shown it: its number, its Group's name, its Card's name,
    and what its GPU `logged`."""

    number: int
    group: str
    card: str
    started_at: datetime
    logged: str


class Renting:
    """Rents a GPU for each session, one per Group and up to the Session cap at once, and forgets none in a restart. A
    session is charged until it reports it ended or, failing that, was asked to end or was last seen running. Its GPU is
    then ended, tried until RunPod does."""

    def __init__(
        self,
        runpod: RunPod,
        clock: Clock,
        gpus: SessionGpus,
        cloudflare: Cloudflare,
        memory_gb: int,
        database: FrontDeskDatabase,
        accounts: Accounts,
        credits: Credits,
    ) -> None:
        self._clock = clock
        self._database = database
        self._accounts = accounts
        self._credits = credits
        self._rentals = Rentals(runpod, gpus, cloudflare, memory_gb, clock)
        self._notes = SessionNotes(database)
        self._watch = SessionWatch(self._rentals, self._notes, credits, database, clock)
        # Held while a start decides whether to rent, so two at once never rent two GPUs, and by whatever must find no
        # GPU rented but not yet noted.
        self._deciding = asyncio.Lock()
        with database.changing() as tables:
            # The Session cap the owner set, in its one row; none until the owner first sets one.
            tables.execute("CREATE TABLE IF NOT EXISTS session_cap (cap INTEGER NOT NULL)")

    @asynccontextmanager
    async def watching(self) -> AsyncIterator[None]:
        """Until the block ends, watches every session until its GPU is ended, and regularly sweeps up what was left."""
        async with self._watch.watching():
            sweeping = asyncio.create_task(self._sweeping())
            try:
                yield
            finally:
                sweeping.cancel()

    async def _sweeping(self) -> None:
        while True:
            try:
                async with self._deciding:
                    await self._rentals.end_all_but(self._notes.not_gone())
            except Exception:
                log.exception("A sweep failed; the next still happens")
            await self._clock.sleep(SWEEP_EVERY.total_seconds())

    async def start_session(self, sign_in_mark: str, group: str, mark: str) -> SessionStart:
        """Lets the Phone signed in with `sign_in_mark` join `group`'s session as a Guest or, if it has none, starts one
        with the Host mark `mark`; or says why not. One `mark` never starts two."""
        async with self._deciding:
            account = self._accounts.account_of(sign_in_mark)
            if account is None:
                return StartFailed("Sign in with Google to start a session.")
            live = self._notes.live()
            begun = self._notes.marked(mark)
            if begun is not None:
                # One mark is one session's for good, so no Phone gets another's by sending its marks.
                if begun in live and (begun.host_mark, begun.host) == (mark, account.id):
                    return _starting(begun, mark)
                return StartFailed("That session has ended. Please start again.")
            joined = next((note for note in live if note.group_id == group), None)
            if joined is not None:
                return _starting(joined, joined.guest_mark)
            if len(live) >= self.session_cap():
                return AllRoomsBusy()
            group_name = self._accounts.group_name(group)
            rental = await self._rentals.rent(
                group_name, lambda dollars_per_hour: self._credits.short_of_starting(account.id, dollars_per_hour)
            )
            if isinstance(rental, str):
                return StartFailed(rental)
            started = self._notes.add(
                rental,
                group_id=group,
                group_name=group_name,
                host=account.id,
                host_mark=mark,
                guest_mark=secrets.token_urlsafe(32),
            )
            log.info("Session %s is starting on the GPU %s, an %s", started.id, rental.gpu, rental.card)
            self._watch.begin(started)
            return _starting(started, mark)

    async def _marked(self, mark: str) -> Note | None:
        """The session whose Host mark, Guests' mark or own invite is `mark`, noted once its GPU is rented."""
        note = self._notes.marked(mark)
        if note is None:
            # Its GPU may still be being rented: noted once this is let in.
            async with self._deciding:
                note = self._notes.marked(mark)
        return note

    async def start_progress(self, mark: str) -> StartProgress:
        """How the session whose Host mark, Guests' mark or own invite is `mark` is going: on its way, the Phone's way in
        once ready, or over. SessionGone for any other mark."""
        note = await self._marked(mark)
        if note is None:
            return SessionGone()
        if note.failed is not None:
            return StartFailed(note.failed)
        hosting = mark == note.host_mark
        if note.over_at is not None:
            if hosting or note.invite is None or not note.may_be_joined(self._clock.now()):
                return SessionGone()
            return SessionJustEnded(note.session_address, note.invite)
        invite = await self._watch.invite(note)
        if invite is not None:
            if not hosting:
                return GuestWayIn(note.session_address, invite)
            answer = await self._rentals.ask(note, HOST_PASS_ASK)
            if answer is not None:
                return WayIn(note.session_address, answer.host_pass, note.guest_mark)
        waiting = invite is None and await self._rentals.state(note) in (GpuState.WAITING, GpuState.STARTING)
        return (GettingAGpu if waiting else SettingUp)(
            expected_seconds=self._credits.receipts.expected_start_up_seconds(),
            elapsed_seconds=int((self._clock.now() - note.rented_at).total_seconds()),
            group_name=note.group_name,
            hosting=hosting,
            session_address=note.session_address,
            invite=note.guest_mark,
        )

    async def joinable_group(self, session_address: str, invite: str) -> str | None:
        """The permanent id of the Group of the session at `session_address` whose invite is `invite`, while its Guests
        may become Members. None for any other."""
        note = self._notes.at(session_address)
        if note is None or not note.may_be_joined(self._clock.now()):
            return None
        kept = await self._watch.invite(note)
        return note.group_id if kept is not None and hmac.compare_digest(invite.encode(), kept.encode()) else None

    async def end_start(self, mark: str) -> EndStartAnswer:
        """Has the session whose Host mark is `mark` end, starting or live. Its Host pays for nothing after."""
        note = await self._marked(mark)
        # An Invite link gives a Guests' mark away, which ends nothing.
        if note is None or mark != note.host_mark:
            return SessionGone()
        self._watch.end(note)
        return StartEnded()

    async def session_receipt(self, mark: str) -> ReceiptAnswer:
        """The Receipt of the session whose Host mark is `mark`, from when its bill is closed."""
        note = self._notes.marked(mark)
        receipt = None if note is None or mark != note.host_mark else self._credits.receipts.of(note.id)
        return ReceiptNotYet() if receipt is None else ReceiptKept(receipt)

    def group_carrying(self, headers: Mapping[str, str]) -> str | None:
        """The permanent id of the Group of the session whose Shared secret `headers` carry, or None. One that is over
        counts until its GPU is ended, so it can save its last voices."""
        note = self._carried_by(headers)
        return None if note is None else note.group_id

    async def session_ended(self, headers: Mapping[str, str], report: SessionReport) -> None:
        """Closes the bill of the session whose Shared secret `headers` carry, as `report` says. `group_carrying` must
        know it. A report made again changes nothing."""
        note = self._carried_by(headers)
        assert note is not None, "only a session's own report reaches this"
        self._watch.ended(note, report)

    def _carried_by(self, headers: Mapping[str, str]) -> Note | None:
        return next((note for note in self._notes.not_gone() if carries(note.shared_secret, headers)), None)

    def live(self) -> list[LiveSession]:
        """Every session starting or live, and not asked to end, first started first."""
        emails = {account.id: account.email for account in self._accounts.every_account()}
        return [LiveSession(note.id, note.group_name, emails[note.host], note.rented_at) for note in self._notes.live()]

    async def end_session(self, session: int) -> bool:
        """Has session number `session` end, as its Host would, and says whether it was starting or live. The running
        Front desk, which this is made beside, then sees to its bill and its GPU."""
        note = next((note for note in self._notes.live() if note.id == session), None)
        if note is None:
            return False
        self._notes.asked_to_end(note.id, self._clock.now())
        await self._rentals.ask(note, END_ASK)
        return True

    def failed_start(self, session: int | None) -> FailedStart | None:
        """Session number `session`, or the newest when None, if it never got ready and its GPU's log was kept. One still
        starting counts."""
        number = self._notes.newest_start_log() if session is None else session
        logged = None if number is None else self._notes.start_log(number)
        if number is None or logged is None:
            return None
        note = self._notes.noted(number)
        return FailedStart(number, note.group_name, note.card, note.rented_at, logged)

    def session_cap(self) -> int:
        """The most sessions that may be starting or live at once."""
        kept = self._database.read("SELECT cap FROM session_cap")
        return kept[0]["cap"] if kept else SESSION_CAP

    def set_session_cap(self, cap: int) -> None:
        """Makes `cap` the most sessions that may be starting or live at once, until it is set again."""
        with self._database.changing() as tables:
            tables.execute("DELETE FROM session_cap")
            tables.execute("INSERT INTO session_cap VALUES (?)", (cap,))

    async def refund(self, sign_in_mark: str) -> RefundOrDeleteAnswer:
        """Refunds the unused bought Credits of the Account the Phone sending `sign_in_mark` is signed in to, unless a
        session it hosts may still spend them."""
        account = self._account_of(sign_in_mark)
        async with self._deciding:
            if any(note.ended_at is None for note in self._hosted_by(account)):
                return EndSessionFirst()
            self._credits.take_to_refund(account)
        await self._credits.finish_refunds()
        return await self._accounts.signed_in(sign_in_mark)

    async def delete_account(self, sign_in_mark: str) -> RefundOrDeleteAnswer:
        """Deletes the Account the Phone sending `sign_in_mark` is signed in to, and refunds its unused bought Credits,
        unless a session it hosts may still save its Group's voices."""
        account = self._account_of(sign_in_mark)
        async with self._deciding:
            if self._hosted_by(account):
                return EndSessionFirst()
            # First, as no Account is left to ask again by once it is deleted.
            self._notes.hand_over(account, to=DELETED)
            await self._accounts.delete(account)
        await self._database.keep_a_copy()
        await self._credits.finish_refunds()
        return await self._accounts.signed_in(sign_in_mark)

    def _account_of(self, sign_in_mark: str) -> str:
        """The Google id of the Account a Phone sending `sign_in_mark`, let in only signed in, is signed in to."""
        account = self._accounts.account_of(sign_in_mark)
        assert account is not None, "only a Phone signed in asks for a refund or a deletion"
        return account.id

    def _hosted_by(self, account: str) -> list[Note]:
        """Every session `account` hosts whose GPU hasn't been ended, over or not."""
        return [note for note in self._notes.not_gone() if note.host == account]


def _starting(note: Note, mark: str) -> Starting:
    """The answer to the Phone that keeps `mark` for the session `note` is of, while it is starting or live."""
    return Starting(mark, mark == note.host_mark, note.session_address, note.guest_mark)
