"""Renting: starting a session's GPU on RunPod and bringing Phones into its session, and renting a GPU to make the
Benchmark's Stored model outputs, each GPU on a Card the Card rule allows."""

import asyncio
import hmac
import logging
import secrets
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Literal, assert_never

from voicewell.accounts import Accounts
from voicewell.clock import Clock
from voicewell.anthropic import TokensUsed
from voicewell.credits import Credits, GpuHeld
from voicewell.front_desk_database import FrontDeskDatabase
from voicewell.phone_link import (
    AccountDeleted,
    AllRoomsBusy,
    DeleteAccountAnswer,
    DeletionHeld,
    EndStartAnswer,
    ReceiptAnswer,
    ReceiptKept,
    ReceiptNotYet,
    GettingAGpu,
    GuestWayIn,
    RefundAnswer,
    Refunded,
    RefundHeld,
    SessionGone,
    SessionStart,
    SettingUp,
    StartEnded,
    StartFailed,
    Starting,
    StartProgress,
    WayIn,
)
from voicewell.renting.front_desk_asks import (
    CREDITS_LOW_ASK,
    END_ASK,
    HAIKU_USED_ASK,
    HOST_PASS_ASK,
    INVITE_ASK,
    CreditsLowAnswer,
    EndingAnswer,
    HaikuUsedAnswer,
    HostPassAnswer,
    InviteAnswer,
    carries,
)
from voicewell.renting.card import Card
from voicewell.renting.cloudflare import Cloudflare
from voicewell.renting.gpus import gpus_command
from voicewell.renting.runpod import SESSION, BenchmarkJob, GpuState, Refused, RentedFor, RentedGpu, RunPod
from voicewell.renting.session_gpus import CODE_PATH, SessionGpus

__all__ = [
    "CODE_PATH",
    "CREDITS_LOW_ASK",
    "END_ASK",
    "HAIKU_USED_ASK",
    "HOST_PASS_ASK",
    "SESSION",
    "BenchmarkJob",
    "Card",
    "CreditsLowAnswer",
    "EndingAnswer",
    "GpuState",
    "HaikuUsedAnswer",
    "HostPassAnswer",
    "INVITE_ASK",
    "InviteAnswer",
    "LONGEST_RUN",
    "Refused",
    "RentedFor",
    "Renting",
    "Sessions",
    "gpus_command",
]

log = logging.getLogger(__name__)

# The Card rule's two owner-set settings: the most a GPU may cost an hour, in dollars, its disk included,
# and the only maker whose Cards are rented, by RunPod's name for it. A change to either is a reviewed code change.
PRICE_LIMIT = Decimal("1.00")
MAKER = "NVIDIA"
# The longest any GPU may run from when it is rented; RunPod itself stops it then, even with the Mac asleep. 2 hours:
# no meeting runs near it, and a runaway GPU costs about $2 at most. A change to it is a reviewed code change.
LONGEST_RUN = timedelta(hours=2)


# Over twice the slowest whole start measured, about 4 minutes (docs/research/gpu-start-times.md).
START_LIMIT = timedelta(minutes=10)
# How often a session's GPU is looked at to see whether its session has ended. An unmeasured starting value.
WATCH_EVERY = timedelta(minutes=1)
# How often tunnels whose session has ended are swept up, besides at each start. An unmeasured starting value.
SWEEP_EVERY = timedelta(hours=1)
# How long after a session ends its Guests may still become Members of its Group, from Ended.
JOINABLE_AFTER_THE_END = timedelta(minutes=30)
# The Host's Phone is warned once its Credits cover this many minutes or fewer.
WARN_AT_MINUTES_LEFT = 5
# The most sessions starting or live at once until the owner sets another, so a bug can't run up many GPUs on the
# owner's RunPod bill before anyone notices. An unmeasured starting value.
SESSION_CAP = 5


@dataclass(frozen=True)
class _OnItsGpu:
    """A session started on the GPU named `gpu`, of the kind RunPod names `card`, costing `dollars_per_hour`, rented at
    `rented_at`, reached through the tunnel named `tunnel` at `session_address`, holding `shared_secret`, with its
    `invite` once it is ready, first found ready at `ready_at`."""

    gpu: str
    card: str
    dollars_per_hour: Decimal
    rented_at: datetime
    tunnel: str
    session_address: str
    shared_secret: str
    invite: str | None
    ready_at: datetime | None


@dataclass(frozen=True)
class _Note:
    """The Front desk's note of one session, kept in its database by `id`: the permanent id of the Group it is held
    for, the Google id of the Host's Account, which pays for it, the Host mark kept by the Phone that started it, the
    mark that lets any other Phone that starts it meanwhile in as a Guest's, where its start got to, and whether it was
    asked to end for lack of Credits."""

    id: int
    group: str
    host: str
    host_mark: str
    guest_mark: str
    start: _OnItsGpu | StartFailed
    out_of_credits: bool


# The table of every session's note. Each is kept until its session is ended, with its GPU gone or stopped and its
# tunnel removed.
_SESSIONS_TABLE = """CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY,
    group_id TEXT NOT NULL,
    host TEXT NOT NULL,
    host_mark TEXT NOT NULL,
    guest_mark TEXT NOT NULL,
    gpu TEXT,
    card TEXT,
    dollars_per_hour TEXT,
    rented_at TEXT,
    tunnel TEXT,
    session_address TEXT,
    shared_secret TEXT,
    invite TEXT,
    ready_at TEXT,
    failed TEXT,
    out_of_credits INTEGER NOT NULL DEFAULT 0,
    ended_at TEXT
)"""
_NOTE_COLUMNS = (
    "id, group_id, host, host_mark, guest_mark, gpu, card, dollars_per_hour, rented_at, tunnel, session_address, "
    "shared_secret, invite, ready_at, failed, out_of_credits"
)


# How the owner's end of a session went: the session was asked to end, its GPU was ended as it didn't answer, or it
# wasn't starting or live.
type Ending = Literal["asked", "gpu_ended", "not_live"]


# Each refund and deletion an Account asked for while hosting, kept until every session it hosts has ended.
_WAITING_TABLE = "CREATE TABLE IF NOT EXISTS waiting (host TEXT NOT NULL, ask TEXT NOT NULL, PRIMARY KEY (host, ask))"
# What an Account's ask kept until its sessions end is: a refund, or deleting the Account, which refunds too.
type _Waiting = Literal["refund", "delete"]


# The Session cap the owner set, in its one row; none until the owner first sets one.
_SESSION_CAP_TABLE = "CREATE TABLE IF NOT EXISTS session_cap (cap INTEGER NOT NULL)"


@dataclass(frozen=True)
class LiveSession:
    """A session starting or live, as the owner is shown it: its number `id`, the permanent id of its `group`, the
    Google id of its `host`, and when its GPU was rented, `started`."""

    id: int
    group: str
    host: str
    started: datetime


def _note_of(row: tuple[Any, ...]) -> _Note:
    """The note kept as `row`, with the columns _NOTE_COLUMNS names."""
    id_, group, host, host_mark, guest_mark, *on_its_gpu, failed, out_of_credits = row
    gpu, card, dollars_per_hour, rented_at, tunnel, session_address, shared_secret, invite, ready_at = on_its_gpu
    start = (
        StartFailed(failed)
        if failed is not None
        else _OnItsGpu(
            gpu,
            card,
            Decimal(dollars_per_hour),
            datetime.fromisoformat(rented_at),
            tunnel,
            session_address,
            shared_secret,
            invite,
            None if ready_at is None else datetime.fromisoformat(ready_at),
        )
    )
    return _Note(id_, group, host, host_mark, guest_mark, start, bool(out_of_credits))


def _starting(note: _Note, mark: str) -> Starting:
    """The answer that the session `note` is of is starting or live, to the Phone that keeps `mark` for it."""
    assert isinstance(note.start, _OnItsGpu), "a session starting or live is on a GPU"
    return Starting(mark, mark == note.host_mark, note.start.session_address, note.guest_mark)


def _held(note: _Note, started: _OnItsGpu) -> GpuHeld:
    """The GPU the session `note` is of holds, `started`, as Credits charges for it."""
    return GpuHeld(started.card, started.dollars_per_hour, started.rented_at, started.ready_at, note.out_of_credits)


@dataclass(frozen=True)
class Sessions:
    """What sessions need of Renting: `gpus` to start and ask their GPUs, `cloudflare` to give each its own Session
    address, `memory_gb`, the GPU memory in GB their build of hearing needs, `database`, where the Front desk keeps
    its note of each, `accounts`, which knows whose Phone is signed in, and `credits`, which says whose Credits cover a
    start."""

    gpus: SessionGpus
    cloudflare: Cloudflare
    memory_gb: int
    database: FrontDeskDatabase
    accounts: Accounts
    credits: Credits


class Renting:
    """Rents GPUs on RunPod for sessions and Benchmark jobs, each on the cheapest free Card the Card rule allows. RunPod
    itself stops each once the longest run has passed since it was rented. Sessions run one per Group, up to the Session
    cap at once, each at its own address and noted in the Front desk's database so a restart forgets none; once one
    ends, its address is removed and a copy kept of the database. Without `sessions`, no session is ever started."""

    def __init__(self, runpod: RunPod, clock: Clock, sessions: Sessions | None = None) -> None:
        self._runpod = runpod
        self._clock = clock
        self._sessions = sessions
        # Held while a start decides whether to rent, so two at once never rent two GPUs.
        self._starting = asyncio.Lock()
        # Each session watched until it ends, by its note's id.
        self._watching: dict[int, asyncio.Task[None]] = {}
        if sessions is not None:
            with sessions.database.changing() as database:
                database.execute(_SESSIONS_TABLE)
                database.execute(_SESSION_CAP_TABLE)
                database.execute(_WAITING_TABLE)

    @asynccontextmanager
    async def watching(self) -> AsyncIterator[None]:
        """Until the block ends, watches every session starting or live, gives each up unless ready in time, notes it
        ended once its GPU is gone or stopped, and regularly sweeps up the tunnels of sessions ended."""
        with self._database().changing() as database:
            rows = database.execute(
                f"SELECT {_NOTE_COLUMNS} FROM sessions WHERE ended_at IS NULL AND gpu IS NOT NULL"
            ).fetchall()
        for row in rows:
            self._watch(_note_of(row))
        sweeping = asyncio.create_task(self._sweeping())
        try:
            yield
        finally:
            sweeping.cancel()
            for task in self._watching.values():
                task.cancel()

    async def _sweeping(self) -> None:
        """Sweeps up what ended sessions left, now and then once every SWEEP_EVERY."""
        while True:
            async with self._starting:
                await self._swept()
            await self._clock.sleep(SWEEP_EVERY.total_seconds())

    async def _swept(self) -> None:
        """Deletes every session's GPU stopped, and removes every tunnel but those of sessions not yet noted ended.
        Called only while holding `_starting`, so no tunnel is removed between being made and noted."""
        for left in await self._runpod.rented():
            if left.rented_for == SESSION and left.state == GpuState.STOPPED:
                await self._runpod.end(left.gpu)
        with self._database().changing() as database:
            rows = database.execute("SELECT tunnel FROM sessions WHERE ended_at IS NULL AND tunnel IS NOT NULL")
            kept = {tunnel for (tunnel,) in rows}
        cloudflare = self._started_sessions().cloudflare
        try:
            for name in await cloudflare.tunnel_names():
                if name not in kept:
                    await cloudflare.remove_tunnel(name)
        except Exception:
            # The next sweep tries again; a left tunnel costs nothing meanwhile.
            log.exception("Couldn't sweep up the tunnels of ended sessions")

    async def start_session(self, sign_in_mark: str, group: str) -> SessionStart:
        """The mark the Phone signed in with `sign_in_mark` keeps, joining `group`'s session as a Guest or starting one
        its Credits cover; or why not, as all rooms busy once the Session cap of sessions is starting or live."""
        async with self._starting:
            account = self._started_sessions().accounts.account_of(sign_in_mark)
            if account is None:
                return StartFailed("Sign in with Google to start a session.")
            live = await self._live_notes()
            joined = next((note for note in live if note.group == group), None)
            if joined is not None:
                return _starting(joined, joined.guest_mark)
            if len(live) >= self.session_cap():
                return AllRoomsBusy()
            # Stopped GPUs and tunnels that ended sessions left are cleared away first.
            await self._swept()
            note = self._noted_new(
                group,
                account.id,
                secrets.token_urlsafe(32),
                secrets.token_urlsafe(32),
                await self._started_on_a_gpu(account.id, self._started_sessions().accounts.group_name(group)),
            )
            if isinstance(note.start, StartFailed):
                return note.start
            self._watch(note)
            return _starting(note, note.host_mark)

    async def start_progress(self, mark: str) -> StartProgress:
        """How the start of the session whose Host mark, Guests' mark (as Invite links carry) or own invite is `mark`
        is going: its way in once ready, the Host's for the Host mark. SessionGone for any other, or once its GPU is gone."""
        with self._database().changing() as database:
            row = database.execute(
                f"SELECT {_NOTE_COLUMNS} FROM sessions WHERE host_mark = ? OR guest_mark = ? OR invite = ? "
                "ORDER BY id DESC LIMIT 1",
                (mark, mark, mark),
            ).fetchone()
        if row is None:
            return SessionGone()
        note = _note_of(row)
        watched = self._watching.get(note.id)
        if watched is not None and watched.done() and not watched.cancelled():
            # Watching the start failed, as when RunPod couldn't end its GPU: asking how it went fails with it.
            watched.result()
        if isinstance(note.start, StartFailed):
            return note.start
        gpu = await self._live_or_starting(note)
        if gpu is None:
            return SessionGone()
        sessions = self._sessions_gpus()
        expected = self._credits().expected_start_up_seconds()
        elapsed = int((self._clock.now() - note.start.rented_at).total_seconds())
        if note.start.invite is None and gpu.state != GpuState.RUNNING:
            return GettingAGpu(expected, elapsed)
        invite = await self._ready(note.id, note.start)
        if invite is None:
            return SettingUp(expected, elapsed)
        address = note.start.session_address
        if mark != note.host_mark:
            return GuestWayIn(address, invite)
        answer = await sessions.ask(HOST_PASS_ASK, address, note.start.shared_secret)
        return SettingUp(expected, elapsed) if answer is None else WayIn(address, answer.host_pass)

    async def _started_on_a_gpu(self, host: str, group_name: str) -> _OnItsGpu | StartFailed:
        """A new session's GPU, for the Group named `group_name`, on the cheapest free Card whose first minutes the
        Account with the Google id `host`'s Credits cover, its Session app at a new Session address; or why there is none."""
        session_gpus = self._sessions_gpus()
        credits = self._credits()
        shared_secret = secrets.token_hex(32)
        tunnel = await self._started_sessions().cloudflare.make_tunnel()
        rented_at = self._clock.now()
        short: str | None = None

        async def started(card: Card) -> tuple[str, Card] | None:
            nonlocal short
            # Cards are tried cheapest first, so once one isn't covered, no dearer one is.
            short = short or credits.short_of_starting(host, card.dollars_per_hour)
            if short is not None:
                return None
            gpu = await session_gpus.start(card, shared_secret, tunnel.token, self._stop_at(), group_name)
            return None if gpu is None else (gpu, card)

        rented = await self._rent_on_the_cheapest_free_card(self._sessions_memory_gb(), started)
        if rented is None:
            await self._removed(tunnel.name)
            return StartFailed(short or "No GPU is free right now.")
        gpu, card = rented
        return _OnItsGpu(
            gpu, card.name, card.dollars_per_hour, rented_at, tunnel.name, tunnel.address, shared_secret, None, None
        )

    async def joinable_group(self, session_address: str, invite: str) -> str | None:
        """The permanent id of the Group of the session at `session_address` whose invite is `invite`, while it is live
        and for JOINABLE_AFTER_THE_END once it has ended. None for any other."""
        with self._database().changing() as database:
            row = database.execute(
                f"SELECT {_NOTE_COLUMNS}, ended_at FROM sessions WHERE session_address = ? ORDER BY id DESC LIMIT 1",
                (session_address,),
            ).fetchone()
        if row is None:
            return None
        note, ended_at = _note_of(row[:-1]), row[-1]
        if not isinstance(note.start, _OnItsGpu):
            return None
        if ended_at is not None and datetime.fromisoformat(ended_at) + JOINABLE_AFTER_THE_END < self._clock.now():
            return None
        kept = note.start.invite
        if kept is None and await self._live_or_starting(note) is not None:
            kept = await self._ready(note.id, note.start)
        return note.group if kept is not None and hmac.compare_digest(invite, kept) else None

    async def group_carrying(self, headers: Mapping[str, str]) -> str | None:
        """The permanent id of the Group of the session starting or live whose Shared secret an ask that arrived with
        `headers` carries, or None when it carries no such session's."""
        return next(
            (
                note.group
                for note in await self._live_notes()
                if isinstance(note.start, _OnItsGpu) and carries(note.start.shared_secret, headers)
            ),
            None,
        )

    def session_cap(self) -> int:
        """The most sessions that may be starting or live at once."""
        with self._database().changing() as database:
            row = database.execute("SELECT cap FROM session_cap").fetchone()
        return SESSION_CAP if row is None else int(row[0])

    def set_session_cap(self, cap: int) -> None:
        """Makes `cap` the most sessions that may be starting or live at once. Sessions already live past it run on."""
        with self._database().changing() as database:
            database.execute("DELETE FROM session_cap")
            database.execute("INSERT INTO session_cap VALUES (?)", (cap,))

    async def live_sessions(self) -> list[LiveSession]:
        """Every session starting or live, first started first."""
        return [
            LiveSession(note.id, note.group, note.host, note.start.rented_at)
            for note in await self._live_notes()
            if isinstance(note.start, _OnItsGpu)
        ]

    async def end_session(self, session: int) -> "Ending":
        """Asks session number `session` to end, as its Host would, or ends its GPU if it doesn't answer; either way its
        Receipt follows once found ended. Ends nothing when it isn't starting or live."""
        note = next((note for note in await self._live_notes() if note.id == session), None)
        if note is None:
            return "not_live"
        assert isinstance(note.start, _OnItsGpu), "a session live or starting is on a GPU"
        if await self._sessions_gpus().ask(END_ASK, note.start.session_address, note.start.shared_secret) is not None:
            return "asked"
        await self._runpod.end(note.start.gpu)
        return "gpu_ended"

    async def end_start(self, mark: str) -> EndStartAnswer:
        """Ends the session whose Host mark is `mark`, starting or live, as the owner's end does, so its GPU and its
        billing stop and its Receipt charges only the minutes begun. Ends nothing for any other mark, a Guest's too."""
        note = next((note for note in await self._live_notes() if hmac.compare_digest(note.host_mark, mark)), None)
        if note is None:
            return SessionGone()
        assert isinstance(note.start, _OnItsGpu), "a session live or starting is on a GPU"
        if note.start.invite is None:
            # Not ready, so no session there can answer an ask to end.
            await self._runpod.end(note.start.gpu)
        else:
            await self.end_session(note.id)
        return StartEnded()

    async def session_receipt(self, mark: str) -> ReceiptAnswer:
        """The Receipt of the session whose Host mark is `mark`, once it is found ended and charged in full."""
        # A live session's Receipt grows each minute, so it is handed over only once ended.
        with self._database().changing() as database:
            row = database.execute(
                "SELECT id FROM sessions WHERE host_mark = ? AND ended_at IS NOT NULL", (mark,)
            ).fetchone()
        receipt = None if row is None else self._credits().receipt(row[0])
        return ReceiptNotYet() if receipt is None else ReceiptKept(receipt)

    async def _live_notes(self) -> list[_Note]:
        """The note of every session whose GPU is starting or live, first started first."""
        with self._database().changing() as database:
            rows = database.execute(
                f"SELECT {_NOTE_COLUMNS} FROM sessions WHERE ended_at IS NULL AND gpu IS NOT NULL ORDER BY id"
            ).fetchall()
        rented = {gpu.gpu for gpu in await self._runpod.rented() if gpu.state != GpuState.STOPPED}
        notes = [_note_of(row) for row in rows]
        return [note for note in notes if isinstance(note.start, _OnItsGpu) and note.start.gpu in rented]

    def _watch(self, note: _Note) -> None:
        """Watches the session `note` is of until it ends."""
        self._watching[note.id] = asyncio.create_task(self._watched(note))

    async def _watched(self, note: _Note) -> None:
        """Charges the session `note` is of to its Host each minute until its GPU is gone or stopped, failing its start
        unless ready by the start limit; then removes its tunnel, notes it ended and keeps a copy of the database."""
        assert isinstance(note.start, _OnItsGpu), "only a session started on a GPU is watched"
        started = note.start
        warned = False
        while await self._live_or_starting(note) is not None:
            assert isinstance(note.start, _OnItsGpu), "a failed start has no GPU live or starting"
            started = note.start
            until_given_up = started.rented_at + START_LIMIT - self._clock.now()
            if started.invite is not None or until_given_up > timedelta(0):
                await self._charged(note, started)
                warned = await self._covered(note, started, warned)
                # Woken exactly at the start limit, however the minutes before it fell.
                await self._clock.sleep(
                    min(WATCH_EVERY, WATCH_EVERY if started.invite is not None else until_given_up).total_seconds()
                )
            elif await self._ready(note.id, note.start) is None:
                await self._runpod.end(note.start.gpu)
                self._noted_failed(
                    note.id, f"The GPU didn't get ready in {START_LIMIT // timedelta(minutes=1)} minutes."
                )
            note = self._noted(note.id)
        self._credits().charge_gpu_ended(note.host, note.id, _held(note, started))
        await self._removed(started.tunnel)
        with self._database().changing() as database:
            database.execute("UPDATE sessions SET ended_at = ? WHERE id = ?", (self._clock.now().isoformat(), note.id))
        async with self._starting:
            try:
                if not self._hosting(note.host):
                    await self._made_what_waited(note.host)
            except Exception:
                # It waits on, made when the Host next asks or their next session ends.
                log.exception("Couldn't make a refund or deletion that waited for its Host's session to end")
        await self.keep_a_copy()

    async def _made_what_waited(self, account: str) -> None:
        """Makes the refund and the deletion of the Account with the Google id `account` that waited for the sessions
        it hosted to end, if it asked for them."""
        with self._database().changing() as database:
            waiting = {ask for (ask,) in database.execute("SELECT ask FROM waiting WHERE host = ?", (account,))}
        sessions = self._started_sessions()
        if "delete" in waiting:
            await sessions.accounts.delete(account)
        elif "refund" in waiting:
            await sessions.credits.refund(account)
        self._no_longer_waiting(account, "refund", "delete")

    def _wait_for_sessions_to_end(self, account: str, ask: "_Waiting") -> None:
        """Keeps the Account with the Google id `account`'s `ask` until every session it hosts has ended."""
        with self._database().changing() as database:
            database.execute("INSERT OR IGNORE INTO waiting VALUES (?, ?)", (account, ask))

    def _no_longer_waiting(self, account: str, *asks: "_Waiting") -> None:
        """Forgets the Account with the Google id `account`'s `asks` kept until its sessions end, as made."""
        with self._database().changing() as database:
            database.executemany("DELETE FROM waiting WHERE host = ? AND ask = ?", [(account, ask) for ask in asks])

    async def refund(self, sign_in_mark: str) -> RefundAnswer:
        """Refunds the unused bought Credits of the Account a Phone sending `sign_in_mark` is signed in to, or holds the
        refund until every session it hosts has ended, so none is cut short by it."""
        sessions = self._started_sessions()
        account = sessions.accounts.account_of(sign_in_mark)
        assert account is not None, "only a Phone signed in asks for a refund"
        # Held so no session starts between deciding and refunding.
        async with self._starting:
            if self._hosting(account.id):
                self._wait_for_sessions_to_end(account.id, "refund")
                return RefundHeld()
            refunded = await sessions.credits.refund(account.id)
            self._no_longer_waiting(account.id, "refund")
        await self.keep_a_copy()
        return Refunded(refunded)

    async def delete_account(self, sign_in_mark: str) -> DeleteAccountAnswer:
        """Deletes the Account a Phone sending `sign_in_mark` is signed in to, or holds its deletion until every session
        it hosts has ended, so none is cut short by it."""
        sessions = self._started_sessions()
        account = sessions.accounts.account_of(sign_in_mark)
        assert account is not None, "only a Phone signed in deletes its Account"
        # Held so no session starts between deciding and deleting.
        async with self._starting:
            if self._hosting(account.id):
                self._wait_for_sessions_to_end(account.id, "delete")
                return DeletionHeld()
            await sessions.accounts.delete(account.id)
            self._no_longer_waiting(account.id, "refund", "delete")
        await self.keep_a_copy()
        return AccountDeleted()

    def _hosting(self, account: str) -> bool:
        """Whether the Account with the Google id `account` hosts a session starting or live, its GPU not yet found gone."""
        with self._database().changing() as database:
            row = database.execute(
                "SELECT 1 FROM sessions WHERE host = ? AND ended_at IS NULL AND gpu IS NOT NULL", (account,)
            ).fetchone()
        return row is not None

    async def keep_a_copy(self) -> None:
        """Keeps a copy of the Front desk's database on the Home shelf, or leaves it to the next copy."""
        try:
            await self._database().keep_a_copy()
        except Exception:
            # The next copy kept holds this one's changes too.
            log.exception("Couldn't keep a copy of the Front desk's database on the Home shelf")

    async def _charged(self, note: _Note, started: _OnItsGpu) -> None:
        """Charges the Host of `note`'s session on `started` for its GPU so far, and for Haiku's tokens so far once the
        session is ready and reports them; an unanswered ask is made again next minute."""
        credits = self._credits()
        credits.charge_gpu(note.host, note.id, _held(note, started))
        if started.invite is None:
            return
        reported = await self._sessions_gpus().ask(HAIKU_USED_ASK, started.session_address, started.shared_secret)
        if reported is not None:
            credits.charge_haiku(note.host, note.id, TokensUsed(reported.input_tokens, reported.output_tokens))

    async def _covered(self, note: _Note, started: _OnItsGpu, warned: bool) -> bool:
        """Asks the session `note` is of to end once its Host's Credits can't cover its next minute, or else to warn
        their Phone, unless `warned`, at 5 or fewer; answers whether warned. An unanswered ask is made next minute."""
        left = self._credits().minutes_left(note.host, started.dollars_per_hour)
        gpus = self._sessions_gpus()
        if left < 1:
            if not note.out_of_credits and await gpus.ask(END_ASK, started.session_address, started.shared_secret):
                with self._database().changing() as database:
                    database.execute("UPDATE sessions SET out_of_credits = 1 WHERE id = ?", (note.id,))
                self._credits().charge_gpu(note.host, note.id, _held(self._noted(note.id), started))
            return warned
        if left <= WARN_AT_MINUTES_LEFT and not warned:
            return await gpus.ask(CREDITS_LOW_ASK, started.session_address, started.shared_secret) is not None
        return warned

    async def _ready(self, note_id: int, started: _OnItsGpu) -> str | None:
        """The invite of the session `started`, noted as `note_id`, once it is ready, asking its GPU until it first
        answers."""
        if started.invite is not None:
            return started.invite
        answer = await self._sessions_gpus().ask(INVITE_ASK, started.session_address, started.shared_secret)
        if answer is None:
            return None
        with self._database().changing() as database:
            database.execute(
                "UPDATE sessions SET invite = ?, ready_at = ? WHERE id = ?",
                (answer.invite, self._clock.now().isoformat(), note_id),
            )
        return answer.invite

    async def _removed(self, tunnel: str) -> None:
        """Removes the tunnel named `tunnel` and its address, or leaves them to the next sweep if Cloudflare fails."""
        try:
            await self._started_sessions().cloudflare.remove_tunnel(tunnel)
        except Exception:
            log.exception("Couldn't remove an ended session's tunnel; the next sweep removes it")

    async def _live_or_starting(self, note: _Note) -> RentedGpu | None:
        """The GPU of the session `note` is of while it is starting or live: rented, and not stopped."""
        if isinstance(note.start, StartFailed):
            return None
        gpu = note.start.gpu
        return next(
            (
                rented
                for rented in await self._runpod.rented()
                if rented.gpu == gpu and rented.state != GpuState.STOPPED
            ),
            None,
        )

    def _noted(self, note_id: int) -> _Note:
        """The note kept as `note_id`."""
        with self._database().changing() as database:
            row = database.execute(f"SELECT {_NOTE_COLUMNS} FROM sessions WHERE id = ?", (note_id,)).fetchone()
        return _note_of(row)

    def _noted_new(
        self, group: str, host: str, host_mark: str, guest_mark: str, start: _OnItsGpu | StartFailed
    ) -> _Note:
        """The note of a new session for `group`, paid for by the Account with the Google id `host`, with `host_mark`,
        `guest_mark` and where its start got to, kept."""
        values: tuple[str | None, ...]
        match start:
            case _OnItsGpu():
                values = (
                    start.gpu,
                    start.card,
                    str(start.dollars_per_hour),
                    start.rented_at.isoformat(),
                    start.tunnel,
                    start.session_address,
                    start.shared_secret,
                    None,
                )
            case StartFailed():
                values = (None, None, None, None, None, None, None, start.why)
            case _:
                assert_never(start)
        with self._database().changing() as database:
            cursor = database.execute(
                "INSERT INTO sessions (group_id, host, host_mark, guest_mark, gpu, card, dollars_per_hour, rented_at,"
                " tunnel, session_address, shared_secret, failed) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (group, host, host_mark, guest_mark, *values),
            )
        assert cursor.lastrowid is not None
        return _Note(cursor.lastrowid, group, host, host_mark, guest_mark, start, False)

    def _noted_failed(self, note_id: int, reason: str) -> None:
        """Notes that the start of the session noted as `note_id` failed, for `reason`."""
        with self._database().changing() as database:
            database.execute("UPDATE sessions SET failed = ? WHERE id = ?", (reason, note_id))

    def _database(self) -> FrontDeskDatabase:
        return self._started_sessions().database

    def _sessions_gpus(self) -> SessionGpus:
        return self._started_sessions().gpus

    def _credits(self) -> Credits:
        return self._started_sessions().credits

    def _sessions_memory_gb(self) -> int:
        return self._started_sessions().memory_gb

    def _started_sessions(self) -> Sessions:
        # Only a Renting handed Sessions is asked about a session; the Benchmark's never is.
        assert self._sessions is not None
        return self._sessions

    async def rent_benchmark_job(
        self,
        job: BenchmarkJob,
        memory_gb: int,
        command: str,
        settings: Callable[[Card], Mapping[str, str]],
        show: Callable[[Mapping[str, Any]], None],
    ) -> Card | None:
        """Rents a GPU for `job` that runs `command` with `settings(card)` set as it boots, and is deleted when it ends.
        Answers its Card after showing the request sent, or None when none is free. Raises Refused if RunPod refuses."""
        sent: dict[Card, Mapping[str, Any]] = {}

        async def rent(card: Card) -> Card | None:
            def keep(request: Mapping[str, Any]) -> None:
                sent[card] = request

            gpu = await self._runpod.rent_to_run(card, job, command, settings(card), self._stop_at(), keep)
            return None if gpu is None else card

        card = await self._rent_on_the_cheapest_free_card(memory_gb, rent)
        if card is None:
            return None
        # Only the request that rented is shown, not those RunPod answered had none free.
        show(sent[card])
        return card

    async def _rent_on_the_cheapest_free_card[Rented](
        self, memory_gb: int, rent: Callable[[Card], Awaitable[Rented | None]]
    ) -> Rented | None:
        """The Card picker: what `rent` answers on the cheapest Card the Card rule allows for `memory_gb` that has one
        free, or None, renting nothing, when none has."""
        # RunPod offers only Secure Cards, and says one has none free only once it is tried.
        for card in sorted(await self._allowed_cards(memory_gb), key=lambda card: card.dollars_per_hour):
            if (rented := await rent(card)) is not None:
                return rented
        return None

    async def _allowed_cards(self, memory_gb: int) -> list[Card]:
        """Every Card the Card rule allows for `memory_gb`, free or not."""
        return [
            card
            for card in await self._runpod.cards()
            if card.dollars_per_hour <= PRICE_LIMIT and card.memory_gb >= memory_gb and card.maker == MAKER
        ]

    def _stop_at(self) -> datetime:
        """When RunPod is to stop a GPU rented now: once the longest run has passed."""
        return self._clock.now() + LONGEST_RUN
