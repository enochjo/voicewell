import math
from collections.abc import Sequence
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from voicewell.front_desk.faked import money_in
from voicewell.front_desk.trials.asking import Asking, Host, cents_in
from voicewell.front_desk.trials.on_a_gpu import MadeUpSession, MadeUpSessions
from voicewell.front_desk.website import asks
from voicewell.gpus.runpod.fake import FakeGpu
from voicewell.hosting import page_asks
from voicewell.hosting.page_asks import Receipt, SessionOver, StartFailed
from voicewell.shared.desk_link import HostKey, SessionOrder
from voicewell.shared.settings import read_settings

_MINUTE = timedelta(minutes=1)
_GONE_WITHIN = timedelta(minutes=5)
_LEFT_ONCE_SPENT_CENTS = 5


class Check:
    def __init__(self, sessions: MadeUpSessions, asking: Asking) -> None:
        self._sessions = sessions
        self._asking = asking
        self._voicewell = sessions.voicewell
        self._luck = sessions.luck
        self._story = sessions.story

    async def everything(self, hosts: Sequence[Host]) -> None:
        self._nothing_is_left()
        paid: dict[str, int] = {host.sign_in: 0 for host in hosts}
        for key, session in self._sessions.by_key.items():
            receipt = await self._receipt_once_over(key, session)
            if receipt is not None:
                paid[session.host.sign_in] += cents_in(receipt.total)
            gpus = [
                gpu for gpu in self._voicewell.runpod.gpus if read_settings(gpu.settings, SessionOrder).host_key == key
            ]
            if len(gpus) > 1:
                self._story.fault(f"a session of {session.group} has {len(gpus)} GPUs")
            elif gpus:
                self._session(session, gpus[0], receipt)
            elif receipt is not None:
                self._story.fault(f"a session of {session.group} with no GPU has a Receipt")
        for host in hosts:
            await self._money(host, paid[host.sign_in])

    def _nothing_is_left(self) -> None:
        for gpu in self._voicewell.runpod.still_rented:
            self._story.fault(f"the GPU {gpu.name} is rented for ever")
        for name in self._voicewell.cloudflare.tunnels:
            self._story.fault(f"the tunnel {name} is left for ever")

    async def _receipt_once_over(self, key: HostKey, session: MadeUpSession) -> Receipt | None:
        on = await self._asking.insisted(page_asks.FOLLOW_START, page_asks.FollowStart(key))
        if not isinstance(on, SessionOver | StartFailed):
            self._story.fault(f"a session of {session.group} is never over")
        answer = await self._asking.insisted(asks.SEE_RECEIPT, asks.SeeReceipt(key))
        return answer if isinstance(answer, Receipt) else None

    def _session(self, session: MadeUpSession, gpu: FakeGpu, receipt: Receipt | None) -> None:
        assert session.started_at is not None
        renting_failed = bool(self._luck.out_between(session.started_at, until=gpu.rented_at + 5 * _MINUTE))
        if receipt is None or not receipt.out_of_credits:
            self._ended_for_no_reason(session, gpu, renting_failed=renting_failed)
        self._gone_in_time(session, gpu)
        if receipt is not None:
            self._bill(session, gpu, receipt)
        elif session.live_at is not None or not (renting_failed or session.end_asked_at is not None):
            self._story.fault(f"{gpu.name} has no Receipt")

    def _ended_for_no_reason(self, session: MadeUpSession, gpu: FakeGpu, *, renting_failed: bool) -> None:
        tapped, stopped_at = session.end_asked_at, session.told_at or session.cut_off_at
        if stopped_at is None or (tapped is not None and stopped_at >= tapped):
            return
        if session.live_at is not None:
            self._story.fault(f"{gpu.name} was live and well, and was ended")
        elif stopped_at < gpu.rented_at + 9.5 * _MINUTE and not renting_failed:
            self._story.fault(f"{gpu.name} was starting well, and was ended")

    def _gone_in_time(self, session: MadeUpSession, gpu: FakeGpu) -> None:
        ends = [end for end in (session.end_answered_at, session.ended_at, session.failed_at) if end is not None]
        if not ends or gpu.ended_at is None:
            return
        out = [
            min(end, gpu.ended_at) - start + _MINUTE
            for start, end in self._luck.out_between(min(ends), until=gpu.ended_at)
        ]
        gone_within = _GONE_WITHIN + (timedelta(hours=1) if self._luck.rents_unsaid else timedelta(0))
        if gpu.ended_at > min(ends) + gone_within + sum(out, timedelta(0)):
            self._story.fault(f"{gpu.name} ended {gpu.ended_at - min(ends)} after its session")

    def _bill(self, session: MadeUpSession, gpu: FakeGpu, receipt: Receipt) -> None:
        assert gpu.ended_at is not None
        ended_by = _ended_by(session, gpu.ended_at)
        if receipt.ended_at > ended_by:
            self._story.fault(f"{gpu.name} is billed until {receipt.ended_at}, but ended at {ended_by}")
        if not timedelta(0) <= gpu.rented_at - receipt.started_at + timedelta(milliseconds=1) <= _MINUTE:
            self._story.fault(f"{gpu.name} is billed from {receipt.started_at}, but was rented at {gpu.rented_at}")
        ended_alone = session.end_asked_at is None and session.told_at is None
        said_all = session.end_heard and ended_alone and not session.was_alone
        used, billed = session.haiku, (receipt.input_tokens, receipt.output_tokens)
        if billed != (used.input_tokens, used.output_tokens) and (said_all or billed[0] > used.input_tokens):
            self._story.fault(f"{gpu.name} is billed {billed} tokens, and used {used}")
        money_came_later = session.host.money_came_at >= receipt.ended_at
        had_enough = cents_in(receipt.credits_after) > _LEFT_ONCE_SPENT_CENTS and not money_came_later
        if receipt.out_of_credits and had_enough:
            self._story.fault(f"{gpu.name} ended for want of Credits, with {receipt.credits_after} left")
        self._sums(gpu, receipt)

    def _sums(self, gpu: FakeGpu, receipt: Receipt) -> None:

        def gpucents_in(minutes: int) -> int:
            return _whole(gpu.card.dollars_per_hour * 100 * minutes / 60)

        lasted = (receipt.ended_at - receipt.started_at) / _MINUTE
        minutes = receipt.start_up_minutes + receipt.session_minutes
        haiku = _whole((receipt.input_tokens * Decimal("0.1") + receipt.output_tokens * Decimal("0.5")) / 10_000)
        if minutes not in (max(1, math.ceil(lasted)), math.ceil(lasted + 0.0001)):
            self._story.fault(f"{gpu.name} lasted {lasted} minutes and is billed {minutes}")
        parts = [cents_in(cost) for cost in (receipt.start_up_cost, receipt.session_cost, receipt.translation_cost)]
        if parts != [gpucents_in(receipt.start_up_minutes), gpucents_in(minutes) - parts[0], haiku]:
            self._story.fault(f"{gpu.name}'s Receipt has a wrong cost: {receipt}")
        if sum(parts) != cents_in(receipt.total):
            self._story.fault(f"{gpu.name}'s Receipt doesn't add up: {receipt}")

    async def _money(self, host: Host, paid: int) -> None:
        answer = await self._asking.refund(host)
        shown = answer.account if isinstance(answer, asks.RefundableChanged) else answer
        if not isinstance(shown, page_asks.AccountShown):
            self._story.fault(f"{host.person.name} still can't be refunded")
            return
        await self._story.clock.sleep(60)
        refunded = sum(sum(self._voicewell.stripe.refunds.get(payment, ())) for payment in host.payments)
        if cents_in(money_in(shown).credits) != host.given - paid - refunded:
            self._story.fault(
                f"{host.person.name} got {host.given}, paid {paid} and was refunded {refunded} cents, but holds {money_in(shown).credits}"
            )
        refundable = money_in(await self._asking.account(host)).refundable
        deleted = await self._asking.insisted(asks.DELETE_ACCOUNT, asks.DeleteAccount(host.sign_in, refundable))
        if not isinstance(deleted, page_asks.SignedOut):
            self._story.fault(f"{host.person.name}'s Account can't be deleted")


def _ended_by(session: MadeUpSession, gpu_ended_at: datetime) -> datetime:
    ends = [gpu_ended_at + 1.5 * _MINUTE]
    if session.end_answered_at is not None:
        ends.append(session.end_answered_at)
    waited_for = session.end_heard and (session.live_at is not None or session.end_asked_at is None)
    if session.ended_at is not None and waited_for:
        ends.append(session.ended_at)
    return min(ends)


def _whole(cents: Decimal) -> int:
    return int(cents.quantize(Decimal(1), ROUND_HALF_UP))
