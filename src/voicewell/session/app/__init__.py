"""The Session app: the app a session runs in, on the GPU started for that session. Whoever runs a session, on a GPU,
the Mac or a played table, puts it together through its constructor; it offers its jobs to them, and through them to
the Front desk asks' GPU end and the Phone link. It knows neither the Front desk asks nor the Shared secret."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta

from voicewell.session.app.lines import Lines, speech_of
from voicewell.session.app.phones import Phones, bubble_sent
from voicewell.session.app.who_spoke_when import Beginning, HeardThrough, WhoSpokeWhen
from voicewell.session.bubbles import BubbleGone, BubbleNow, Bubbles
from voicewell.session.bubbles.translator import MeteredTranslator
from voicewell.session.config import TranslationSection
from voicewell.session.group_voices import EnrolledVoice, GroupVoices
from voicewell.session.trace import Recorder
from voicewell.session.transcript import Dials, SavedLine, TranscriptChange, VoicesMerged
from voicewell.shared.anthropic import TokensUsed
from voicewell.shared.clock import Clock
from voicewell.shared.phone_link import (
    Admission,
    Arrival,
    EndSession,
    FromPhoneOnText,
    NameVoice,
    Phone,
    Recording,
    TargetLanguageChosen,
)

__all__ = ["HeardThrough", "SessionApp", "WhoSpokeWhen", "bubble_sent"]

# How long before RunPod stops a session's GPU the session ends itself, so it ends cleanly, its last voices saved:
# 1 h 55 min from the rental, for RunPod's 2-hour stop. Guessed.
ENDS_BEFORE_STOP = timedelta(minutes=5)


class SessionApp:
    """One session, until its GPU is ended, hearing every Phone as `who_spoke_when` says. Each Phone in it is sent every
    line, voice change and Voice name as it happens, and every Bubble in the language it says it speaks; its Source
    languages, those its Phones speak of `speakable`, are followed by speech from each change on. Enrolled voices are
    kept as they change, so a session ending early loses none."""

    def __init__(
        self,
        who_spoke_when: WhoSpokeWhen,
        clock: Clock,
        voices: GroupVoices,
        group_name: str,
        speakable: frozenset[str],
        dials: Dials,
        translation: TranslationSection,
        translator: MeteredTranslator,
        recorder: Recorder,
        bubble_watched: Callable[[str, BubbleNow | BubbleGone], None] = lambda _language, _bubble: None,
    ) -> None:
        self._clock = clock
        self._translator = translator
        # Told each Bubble change, by its Target language, just before Phones are, with what no Phone is sent of it: a
        # played table keeps them.
        self._bubble_watched = bubble_watched
        self._voices = voices
        read = voices.read(self._changed_elsewhere)
        self._phones = Phones(clock, group_name, read is not None, speakable)
        self._lines = Lines()
        self._who_spoke_when = who_spoke_when.begin(Beginning(clock, dials, read or (), recorder, self._changed))
        self._bubbles = Bubbles(translator, clock, translation, self._bubble_changed, recorder, frozenset())
        # Set once the session is to end, whatever ends it.
        self._end_asked = asyncio.Event()

    async def give_host_pass(self) -> str:
        """A fresh Host pass: the one Phone that first arrives with it is let in as the Host's Phone."""
        return self._phones.new_host_pass()

    async def give_invite(self) -> str:
        """The session's invite: every Phone that arrives with it is let in as a Guest's Phone."""
        return self._phones.invite

    async def end(self) -> None:
        """Ends the session as it ends ENDS_BEFORE_STOP before its GPU's stop, as when its Host's Credits run out."""
        self._end_asked.set()

    async def credits_are(self, *, low: bool) -> None:
        """Holds whether the Host's Credits are `low` from now on, telling every Host's Phone in the session when that
        changes and each as it is let in."""
        await self._phones.credits_are(low=low)

    def haiku_used(self) -> TokensUsed:
        """Every token Anthropic has charged the session for so far, of Haiku's answers."""
        return self._translator.used

    async def admit(self, arrival: Arrival, phone: Phone) -> Admission:
        """Keeps the PhoneJobs promise: an unused Host pass lets in the Host's Phone, the session's invite a Guest's,
        and none else. One let in is told all shown so far, its Bubbles once it chooses, and any end of the session."""
        if not self._phones.let_in(arrival, phone, self._lines.so_far()):
            return Admission.REFUSED
        self._follow_languages()
        return Admission.LET_IN

    def left(self, phone: Phone) -> None:
        """Keeps the PhoneJobs promise: the Phone is no longer kept, nor the language it spoke."""
        self._phones.left(phone)
        self._follow_languages()

    def heard_from(self, phone: Phone, message: FromPhoneOnText) -> None:
        """Keeps the PhoneJobs promise: a voice's naming goes to the Transcript; only the Host's Phone ends the session;
        a Phone reads in the language it chose, on a first choice sent all its Bubbles so far, then told it joined."""
        match message:
            case NameVoice(voice, name):
                self._who_spoke_when.name(voice, name)
            case EndSession():
                # A Guest's Phone can't end the session for everyone, so its ask is dropped.
                if self._phones.is_hosts(phone):
                    self._end_asked.set()
            case TargetLanguageChosen(language):
                before = self._phones.choose(phone, language)
                self._follow_languages()
                self._phones.begin_reading(phone, before, self._bubbles.shown_in(language))

    async def record(self, recording: Recording) -> None:
        """Keeps the PhoneJobs promise: every Recording is heard into the session's Transcript."""
        await self._who_spoke_when.record(recording)

    async def lost(self) -> None:
        """Keeps the PhoneJobs promise: the session is lost once hearing fails, such as when its Listener does."""
        await self._who_spoke_when.lost()

    async def heard_everything(self) -> None:
        """Returns once hearing has finished, or the session is lost, with every Saved line sent and every Bubble
        showing its whole translation. Call it once every Recording so far has ended."""
        await self._who_spoke_when.heard_everything()
        self._bubbles.heard_everything()
        await self._phones.told_all()

    async def translated_everything(self) -> None:
        """Returns once every translation asked for so far has answered, each Bubble it changed sent to each Phone
        still kept that reads it."""
        await self._bubbles.translated_everything()
        await self._phones.told_all()

    async def ended(self, stop_at: datetime) -> datetime:
        """When the session ended, as soon as it has: its Host or the Front desk asked, its hearing failed, every Phone
        left, or RunPod's stop at `stop_at` is near. Each Phone is being told. Call it once, then `finished`."""

        async def stop_is_near() -> None:
            await self._clock.sleep((stop_at - ENDS_BEFORE_STOP - self._clock.now()).total_seconds())

        async def end_after(happened: Callable[[], Awaitable[None]]) -> None:
            await happened()
            self._end_asked.set()

        async with asyncio.TaskGroup() as running:
            # A session that hears nobody again would go on costing its Host, so a lost one ends too.
            endings = [
                running.create_task(end_after(happened))
                for happened in (stop_is_near, self._phones.left_empty, self._who_spoke_when.lost)
            ]
            await self._end_asked.wait()
            for ending in endings:
                ending.cancel()
        ended_at = self._clock.now()
        self._phones.tell_ended()
        return ended_at

    async def finished(self) -> None:
        """Returns once every change to the Group's Enrolled voices is saved and every Phone still here has been sent
        all it was told."""
        await self._voices.saved()
        await self._phones.told_all()

    def saved(self) -> tuple[SavedLine, ...]:
        """Every Saved line so far, as the Transcript saved it, in the order saved, in the voice it has now: each
        line's place is its id in the lines its Phones are sent."""
        return self._lines.saved

    def _changed(self, change: TranscriptChange, heard_to: float) -> None:
        """Hands on a change to the Transcript, the session having heard up to `heard_to`: to every Phone, the Group's
        voices and Bubbles."""
        # A language read on in may have run out, and speech alone is translated, so it stops before any more.
        self._follow_languages()
        told, renamed = self._lines.follow(change)
        self._phones.tell(told)
        for voice in change.enrolled:
            self._voices.keep(voice)
        for forgotten in change.forgotten:
            self._voices.forget(forgotten)
        rebuilt: dict[str, list[int]] = {}
        for moved in change.voices_changed:
            made_one = (
                self._bubbles.merged(moved.was, moved.voice)
                if isinstance(moved, VoicesMerged)
                else self._bubbles.moved(moved.was, moved.voice, moved.lines)
            )
            for language, bubbles in made_one.items():
                rebuilt.setdefault(language, []).extend(bubbles)
        self._phones.tell_corrected(renamed, rebuilt)
        self._bubbles.heard(speech_of(change), heard_to)

    def _changed_elsewhere(self, voice_id: str, voice: EnrolledVoice | None) -> None:
        """Follows an Enrolled voice's change made elsewhere, found as this session saved it."""
        self._who_spoke_when.changed_elsewhere(voice_id, voice)

    def _follow_languages(self) -> None:
        """Hears and translates from now on in the languages its Phones speak and read."""
        self._who_spoke_when.hear_in(self._phones.source_languages)
        self._bubbles.speak(self._phones.source_languages)
        self._bubbles.read_in(self._phones.read_in, kept=self._phones.once_read_in)

    def _bubble_changed(self, language: str, bubble: BubbleNow | BubbleGone) -> None:
        self._bubble_watched(language, bubble)
        self._phones.tell_bubble(language, bubble)
