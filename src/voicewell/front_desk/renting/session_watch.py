"""The Session watch: sees every session through, from its start until its GPU is ended, charging its Host on the way."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

from voicewell.front_desk.credits import Credits, HostedSession
from voicewell.front_desk.database import FrontDeskDatabase
from voicewell.front_desk.renting.rentals import Rentals
from voicewell.front_desk.renting.runpod import GpuState
from voicewell.front_desk.renting.session_notes import Note, SessionNotes
from voicewell.shared.anthropic import TokensUsed
from voicewell.shared.clock import Clock
from voicewell.shared.front_desk_asks import END_ASK, HAIKU_USED_ASK, INVITE_ASK, SessionReport, credits_ask

__all__ = ["SessionWatch"]

log = logging.getLogger(__name__)

# Over twice the slowest whole start measured, about 4 minutes (docs/research/gpu-start-times.md).
START_LIMIT = timedelta(minutes=10)
# How often a session is looked at, to charge for it or, once over, to end its GPU. An unmeasured starting value.
WATCH_EVERY = timedelta(minutes=1)
# How long a session not seen running is given to be seen again, as RunPod may leave a GPU out for a moment, before it is
# taken to have ended. Guessed.
SEEN_AGAIN_WITHIN = timedelta(minutes=2)
# How long a session is given, once asked to end, to report that it has, and once ended, to save its last Enrolled voices
# and exit, before its GPU is ended. Voicewell pays for it. An unmeasured starting value.
EXITS_WITHIN = timedelta(seconds=30)
# How often a session asked to end is asked again until it reports that it has, as one ask may be lost. Guessed.
ASKED_TO_END_EVERY = timedelta(seconds=10)
# A Host's Credits are low while they cover this many minutes or fewer.
LOW_AT_MINUTES_LEFT = 5


class SessionWatch:
    """Charges a session's Host each minute until it reports it ended or, failing that, was asked to end or was last seen
    running. Its GPU is then ended, tried until RunPod does. One whose Host's Credits run out is asked to end. What the
    GPU of one never ready logged is kept."""

    def __init__(
        self, rentals: Rentals, notes: SessionNotes, credits: Credits, database: FrontDeskDatabase, clock: Clock
    ) -> None:
        self._rentals = rentals
        self._notes = notes
        self._credits = credits
        self._database = database
        self._clock = clock
        # Each session watched until its GPU is ended, by its number.
        self._watching: dict[int, asyncio.Task[None]] = {}

    @asynccontextmanager
    async def watching(self) -> AsyncIterator[None]:
        """Until the block ends, watches every session begun, those begun before a restart too."""
        for note in self._notes.not_gone():
            self.begin(note)
        try:
            yield
        finally:
            for task in self._watching.values():
                task.cancel()

    def begin(self, note: Note) -> None:
        """Watches the session `note` is of from how it stands now until its GPU is ended."""
        if note.id in self._watching:
            self._watching[note.id].cancel()
        self._watching[note.id] = asyncio.create_task(self._watched(note.id))

    def end(self, note: Note) -> None:
        """Has the session `note` is of end, starting or live. Its Host pays for nothing after now."""
        if note.over_at is None:
            self._notes.asked_to_end(note.id, self._clock.now())
            self.begin(note)

    def ended(self, note: Note, report: SessionReport) -> None:
        """Closes the bill of the session `note` is of, as its `report` says. One already closed stays as it is."""
        if note.ended_at is None:
            self._close_the_bill(note, self._clock.now() - report.ago, used=report.haiku_used)
            self.begin(note)

    async def invite(self, note: Note) -> str | None:
        """The invite of the session `note` is of once it is ready, asking it until it first answers."""
        if note.invite is not None:
            return note.invite
        answer = await self._rentals.ask(note, INVITE_ASK)
        if answer is None:
            return None
        now = self._clock.now()
        self._notes.ready(note.id, answer.invite, now)
        log.info(
            "Session %s is ready, %.0f s after its GPU was rented", note.id, (now - note.rented_at).total_seconds()
        )
        return answer.invite

    async def _watched(self, session: int) -> None:
        while True:
            try:
                until_next = await self._looked_at(session)
            except Exception:
                log.exception("A look at session %s failed; the next still happens", session)
                until_next = WATCH_EVERY
            if until_next is None:
                return
            await self._clock.sleep(until_next.total_seconds())

    async def _looked_at(self, session: int) -> timedelta | None:
        """Charges session number `session` while it is live, then ends it and its GPU. Says how long until it is to be
        looked at again, or None once its GPU is ended."""
        note = self._notes.noted(session)
        if note.over_at is None:
            await self._charged_while_live(note)
            note = self._notes.noted(session)
            if note.over_at is None:
                return WATCH_EVERY
        left = note.over_at + EXITS_WITHIN - self._clock.now()
        if note.ended_at is None:
            if note.invite is not None and left > timedelta(0):
                await self._rentals.ask(note, END_ASK)
                return min(left, ASKED_TO_END_EVERY)
            # One not ready has no session to report its end, and any other had its while to.
            self._close_the_bill(note, note.over_at)
        if left > timedelta(0):
            return left
        # Read last here, as RunPod forgets a GPU's log once the GPU is ended.
        await self._keep_start_log(note)
        await self._rentals.end(note)
        self._notes.gone(session, self._clock.now())
        await self._database.keep_a_copy()
        return None

    async def _keep_start_log(self, note: Note) -> None:
        """Keeps what the GPU of the session `note` is of has logged, while the session isn't ready."""
        if note.invite is None and (logged := await self._rentals.log(note)) is not None:
            self._notes.keep_start_log(note.id, logged)

    async def _charged_while_live(self, note: Note) -> None:
        """Charges the Host of the session `note` is of for it so far, and has it end once their Credits can't cover its
        next minute. Closes its bill instead if it wasn't ready in time or is gone."""
        now = self._clock.now()
        invite = await self.invite(note)
        if invite is None:
            # At each look, as RunPod deletes a GPU, and its log, soon after its start-up fails.
            await self._keep_start_log(note)
        if invite is None and now >= note.rented_at + START_LIMIT:
            minutes = START_LIMIT // timedelta(minutes=1)
            self._close_the_bill(note, now, failed=f"The GPU didn't get ready in {minutes} minutes.")
            return
        told = None if invite is None else await self._rentals.ask(note, HAIKU_USED_ASK)
        if told is None:
            if invite is not None:
                log.warning("Session %s was ready but isn't answering", note.id)
            # A session that answers runs, whatever RunPod says of its GPU.
            match await self._rentals.state(note):
                case "gone" | GpuState.STOPPED:
                    if now >= note.seen_at + SEEN_AGAIN_WITHIN:
                        self._close_the_bill(note, note.seen_at)
                    return
                case "unknown":
                    return
                case GpuState.WAITING | GpuState.STARTING | GpuState.RUNNING:
                    pass
        self._notes.seen(note.id, now)
        used = None if told is None else TokensUsed(told.input_tokens, told.output_tokens)
        left = self._credits.charge(self._hosted(note.id), used)
        if left < 1:
            self._notes.asked_to_end(note.id, now)
        if invite is not None:
            await self._rentals.ask(note, credits_ask(low=left <= LOW_AT_MINUTES_LEFT))

    def _close_the_bill(
        self, note: Note, ended_at: datetime, *, used: TokensUsed | None = None, failed: str | None = None
    ) -> None:
        """Closes for good the bill of the session `note` is of, ended at `ended_at`, for Haiku's tokens `used`, or as
        charged before when None. `failed` says why its start did, if so."""
        with self._database.changing():
            self._credits.close(self._hosted(note.id), used, ended_at)
            self._notes.ended(note.id, ended_at, failed)

    def _hosted(self, session: int) -> HostedSession:
        """Session number `session`, as its Host pays for it."""
        # Read again, as it may have got ready since.
        note = self._notes.noted(session)
        return HostedSession(
            note.id, note.host, note.group_name, note.card, note.dollars_per_hour, note.rented_at, note.ready_at
        )
