"""The Session app: the app a session runs in, on the GPU started for that session. Whoever runs a session, on a GPU,
the Mac or a played table, puts it together through its constructor; it offers its jobs to them, and through them to
the Front desk asks' GPU end and the Phone link. It knows neither the Front desk asks nor the Shared secret."""

import asyncio
import dataclasses
import math
import secrets
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from typing import Protocol

from voicewell import group_voices, languages, transcript
from voicewell.anthropic import TokensUsed
from voicewell.bubbles import BubbleGone, BubbleNow, Bubbles, Speech
from voicewell.bubbles.translator import Translator
from voicewell.clock import Clock
from voicewell.group_voices import GroupVoices
from voicewell.hearing import HeardBeat, Hearing
from voicewell.settings import TranslationSection
from voicewell.trace import Recorder
from voicewell.phone_link import (
    Admission,
    Arrival,
    ArrivalWithHostPass,
    ArrivalWithInvite,
    Bubble,
    BubbleEnded,
    Corrected,
    EndSession,
    FromPhoneOnText,
    GuestsPhone,
    HostsCredits,
    HostsPhone,
    LineSaved,
    LiveLine,
    LiveLineEnded,
    NameVoice,
    Phone,
    TargetLanguageChosen,
    Recording,
    SessionChange,
    SessionEnded,
    SessionLanguages,
    VoiceChanged,
    VoiceNamed,
    VoicesNotRead,
)
from voicewell.session_app.hand_off import (
    FollowedElsewhere,
    HandedOn,
    HandOff,
    HeardToTheEnd,
    KeepingHandOff,
    KeptTranscript,
    Named,
    ReplayedWhoSpokeWhen,
    Took,
    WhoSpokeWhen,
)
from voicewell.transcript import Dials, LiveLineHeard, SavedLine, Transcript, TranscriptChange, VoicesMerged

__all__ = ["HandOff", "KeepingHandOff", "SessionApp", "WhoSpokeWhen", "bubble_sent"]

# A Bubble's voice while it shows none, before its first Saved line.
_NO_VOICE = 0

# How long before RunPod stops a session's GPU the session ends itself, so it ends cleanly, its last voices saved:
# 1 h 55 min from the rental, for RunPod's 2-hour stop. Guessed.
ENDS_BEFORE_STOP = timedelta(minutes=5)

# How long a language is still translated into once a Phone reading it leaves, as the Host pays for it: the owner's choice.
READ_ON_FOR = timedelta(minutes=1)


class SessionApp:
    """One session, until its GPU is ended, hearing every Phone as `who_spoke_when` says. Each Phone in it is sent every
    line, voice change and Voice name as it happens, and every Bubble in the language it says it speaks; its Source
    languages, those its Phones speak of `speakable`, are followed by speech from each change on. Enrolled voices are
    kept as they change, so a session ending early loses none; `haiku_used` gives the Haiku tokens charged so far."""

    def __init__(
        self,
        who_spoke_when: WhoSpokeWhen,
        clock: Clock,
        voices: GroupVoices,
        group_name: str,
        speakable: frozenset[str],
        dials: Dials,
        translation: TranslationSection,
        translator: Translator,
        recorder: Recorder,
        bubble_watched: Callable[[str, BubbleNow | BubbleGone], None] | None = None,
        *,
        haiku_used: Callable[[], TokensUsed],
    ) -> None:
        self._clock = clock
        self._haiku_used = haiku_used
        # Told each Bubble change in each Target language as Phones reading it are, as a played table keeps them.
        self._bubble_watched = bubble_watched
        # Set once the Host's Phone or the Front desk asks to end the session.
        self._end_asked = asyncio.Event()
        # Whether every Phone in the session has been told it has ended, as each let in from then on is too.
        self._told_ended = False
        # Set once the session has ended, then once the Front desk has asked for Haiku's tokens since.
        self._has_ended = False
        self._haiku_reported = asyncio.Event()
        self._unused_host_passes: set[str] = set()
        # Every Phone let in as the Host's that hasn't left, the only ones that may end the session.
        self._hosts: set[Phone] = set()
        # Whether the Host's Credits are low, as the Front desk last said.
        self._credits_low = False
        # One invite for the whole session, so every Phone the Host shares it with gets in.
        self._invite = secrets.token_urlsafe(16)
        self._voices = voices
        # Told every Phone, as it is let in.
        self._group_name = group_name
        read = voices.read(self._changed_elsewhere)
        # Told the Host's Phone, as it is let in.
        self._voices_not_read = read is None
        enrolled = tuple(transcript.EnrolledVoice(voice.id, voice.name, voice.voiceprint) for voice in read or ())
        self._speakable = speakable
        # The languages its Phones speak, of those it may hear: none until a Phone chooses one.
        self._source_languages: frozenset[str] = frozenset()

        def transcript_made(saying: Recorder) -> Transcript:
            return Transcript(self._source_languages, dials, enrolled, saying)

        # Who-spoke-when's hand-off to Bubbles, as a played table keeps it or replays it instead of hearing (ADR 180).
        self._transcript: Transcript | KeptTranscript | ReplayedWhoSpokeWhen
        self._hearing: Hearing | ReplayedWhoSpokeWhen
        if isinstance(who_spoke_when, HandOff):
            replayed = ReplayedWhoSpokeWhen(who_spoke_when, clock, clock.now(), recorder, self._handed)
            self._transcript = self._hearing = replayed
        elif isinstance(who_spoke_when, KeepingHandOff):
            self._transcript = KeptTranscript(transcript_made, recorder, who_spoke_when, clock)
            self._hearing = Hearing(who_spoke_when.listener, clock, self)
        else:
            self._transcript = transcript_made(recorder)
            self._hearing = Hearing(who_spoke_when, clock, self)
        # Each voice's Voice name, as told Phones, by its number.
        self._names: dict[int, str] = {}
        # Every Saved line so far, as sent to Phones, in the order saved, each line's id its place here.
        self._saved: list[LineSaved] = []
        # The same lines as the Transcript saved them.
        self._lines: list[SavedLine] = []
        # Every Live line shown now, as last sent to Phones, by its id.
        self._live: dict[int, LiveLine] = {}
        # Every Phone let in that hasn't left, each reached through the Phone link, with the language it says it
        # speaks, which it reads in, or None until it chooses.
        self._phones: dict[Phone, str | None] = {}
        # Each language a Phone that left was reading, whose Bubbles are kept, so one back after its connection dropped is
        # sent them; and those still read on in, with when each stops, READ_ON_FOR after the last such Phone left.
        self._read_by_those_gone: set[str] = set()
        self._read_on_until: dict[str, datetime] = {}
        # By Phone, the Bubbles in the language it speaks that began before it changed to it, which it is never sent,
        # so the Bubbles it already shows stay as they were and only speech from its change on follows its language.
        self._passed_over: dict[Phone, frozenset[int]] = {}
        # The latest beat each Phone still being heard was heard at, by its name. Bubbles end by the least of these, so
        # a Phone whose audio lags can't end its speaker's Bubble before their words arrive.
        self._heard_to: dict[str, float] = {}
        self._bubbles = Bubbles(translator, clock, translation, self._bubble_changed, recorder, self._source_languages)

    async def give_host_pass(self) -> str:
        """A fresh Host pass: the one Phone that first arrives with it is let in as the Host's Phone."""
        host_pass = secrets.token_urlsafe(16)
        self._unused_host_passes.add(host_pass)
        return host_pass

    async def give_invite(self) -> str:
        """The session's invite: every Phone that arrives with it is let in as a Guest's Phone."""
        return self._invite

    async def end(self) -> None:
        """Ends the session as it ends ENDS_BEFORE_STOP before its GPU's stop, as when its Host's Credits run out."""
        self._end_asked.set()

    async def credits_are(self, *, low: bool) -> None:
        """Holds whether the Host's Credits are `low` from now on, telling every Host's Phone in the session when that
        changes and each as it is let in."""
        if low == self._credits_low:
            return
        self._credits_low = low
        for phone in self._hosts:
            phone.tell(HostsCredits(low))
        await self._told_all()

    def haiku_used(self) -> TokensUsed:
        """Every token Anthropic has charged the session for so far, of Haiku's answers."""
        if self._has_ended:
            self._haiku_reported.set()
        return self._haiku_used()

    async def haiku_reported(self) -> None:
        """Returns once the session has ended and the Front desk has since been told every token Haiku used."""
        await self._haiku_reported.wait()

    async def admit(self, arrival: Arrival, phone: Phone) -> Admission:
        """Keeps the PhoneJobs promise: an unused Host pass lets in the Host's Phone, the session's invite a Guest's,
        and none else. One let in is told all shown so far, its Bubbles once it chooses, and any end of the session."""
        match arrival:
            case ArrivalWithHostPass(host_pass) if host_pass in self._unused_host_passes:
                self._unused_host_passes.remove(host_pass)
                self._hosts.add(phone)
                phone.tell(HostsPhone(self._invite, phone.audio_path, self._group_name))
                phone.tell(HostsCredits(self._credits_low))
                if self._voices_not_read:
                    phone.tell(VoicesNotRead())
            case ArrivalWithInvite(invite) if invite == self._invite:
                phone.tell(GuestsPhone(phone.audio_path, self._group_name))
            case _:
                return Admission.REFUSED
        told: list[LineSaved | LiveLine | VoiceNamed] = [*self._saved, *self._live.values()]
        told.extend(VoiceNamed(voice, name) for voice, name in self._names.items())
        for message in told:
            phone.tell(message)
        self._phones[phone] = None
        self._follow_languages()
        self._tell_languages(phone, "joined", None)
        if self._told_ended:
            phone.tell(SessionEnded())
        return Admission.LET_IN

    def left(self, phone: Phone) -> None:
        """Keeps the PhoneJobs promise: the Phone is no longer kept, nor the language it spoke."""
        spoke = self._phones.pop(phone)
        self._passed_over.pop(phone, None)
        self._hosts.discard(phone)
        if spoke is not None:
            self._read_by_those_gone.add(spoke)
            self._read_on_until[spoke] = self._clock.now() + READ_ON_FOR
        self._follow_languages()
        self._tell_languages(phone, "left", spoke)

    def heard_from(self, phone: Phone, message: FromPhoneOnText) -> None:
        """Keeps the PhoneJobs promise: a voice's naming goes to the Transcript; only the Host's Phone ends the session;
        a Phone reads in the language it chose, on a first choice sent all its Bubbles so far, then told it joined."""
        match message:
            case NameVoice(voice, name):
                self._changed(self._transcript.name(voice, name))
            case EndSession():
                # A Guest's Phone can't end the session for everyone, so its ask is dropped.
                if phone in self._hosts:
                    self._end_asked.set()
            case TargetLanguageChosen(language):
                spoke = self._phones[phone]
                self._phones[phone] = language
                self._follow_languages()
                if spoke is None:
                    for bubble in self._bubbles.shown_in(language):
                        phone.tell(bubble_sent(bubble))
                elif spoke != language:
                    self._passed_over[phone] = frozenset(bubble.id for bubble in self._bubbles.shown_in(language))
                self._tell_languages(phone, "joined" if spoke is None else "changed", language)

    def _changed_elsewhere(self, voice_id: str, voice: group_voices.EnrolledVoice | None) -> None:
        """Follows a Enrolled voice's change made elsewhere, found as this session saved it."""
        followed = None if voice is None else transcript.EnrolledVoice(voice.id, voice.name, voice.voiceprint)
        self._changed(self._transcript.changed_elsewhere(voice_id, followed))

    async def record(self, recording: Recording) -> None:
        """Keeps the PhoneJobs promise: every Recording is heard into the session's Transcript."""
        if isinstance(self._transcript, KeptTranscript):
            recording = self._transcript.recording_kept(recording)
        await self._hearing.record(recording)

    async def lost(self) -> None:
        """Keeps the PhoneJobs promise: the session is lost once hearing fails, such as when its Listener does."""
        await self._hearing.lost()

    async def heard_everything(self) -> None:
        """Returns once hearing has finished, or the session is lost, with every Saved line sent and every Bubble
        showing its whole translation. Call it once every Recording so far has ended."""
        await self._hearing.heard_everything()
        self._bubbles.heard_everything()
        await self._told_all()

    async def translated_everything(self) -> None:
        """Returns once every translation asked for so far has answered, each Bubble it changed sent to each Phone
        still kept that reads it."""
        await self._bubbles.translated_everything()
        await self._told_all()

    async def _told_all(self) -> None:
        # What is told each Phone is only on its way: it is sent before this returns.
        for phone in list(self._phones):
            await phone.told_all()

    async def ended(self, stop_at: datetime) -> None:
        """Returns once the session has ended, when the Host's Phone or the Front desk asks, or ENDS_BEFORE_STOP before
        `stop_at`, when RunPod stops its GPU, and never otherwise, each Phone told so and every Enrolled voice saved. Call it once."""

        async def run_out() -> None:
            await self._clock.sleep((stop_at - ENDS_BEFORE_STOP - self._clock.now()).total_seconds())
            self._end_asked.set()

        async with asyncio.TaskGroup() as running:
            running_out = running.create_task(run_out())
            await self._end_asked.wait()
            running_out.cancel()
        self._told_ended = True
        for phone in self._phones:
            phone.tell(SessionEnded())
        await self._voices.saved()
        await self._told_all()
        self._has_ended = True

    async def voices_saved(self) -> None:
        """Returns once every change to the Group's Enrolled voices so far is saved, or failed to save and was
        logged."""
        await self._voices.saved()

    def saved(self) -> tuple[SavedLine, ...]:
        """Every Saved line so far, as the Transcript saved it, in the order saved, in the voice it has now: each
        line's place is its id in the lines its Phones are sent."""
        return tuple(self._lines)

    def take(self, heard: HeardBeat) -> None:
        """Keeps the Transcribing promise: the Transcript takes what was heard at the beat."""
        for phone in heard.heard:
            self._heard_to[phone.phone] = heard.beat.at
        self._changed(self._transcript.take(heard))

    def heard_to_the_end(self, phone: str) -> None:
        """Keeps the Transcribing promise: the Transcript saves what is left of the Phone named `phone`."""
        self._heard_to.pop(phone, None)
        self._changed(self._transcript.heard_to_the_end(phone))

    def _handed(self, handed: HandedOn) -> None:
        """Hands on a change replayed from who-spoke-when's hand-off, as if Hearing had handed on what it followed."""
        match handed.followed:
            case Took(phones, beat_at):
                for phone in phones:
                    self._heard_to[phone] = beat_at
            case HeardToTheEnd(phone):
                self._heard_to.pop(phone, None)
            case Named() | FollowedElsewhere():
                raise AssertionError("only changes that followed hearing are handed on as Hearing hands them")
        self._changed(handed.change)

    def _changed(self, change: TranscriptChange) -> None:
        # Speech alone is translated, so a language read on in need stop only before more speech.
        if any(until <= self._clock.now() for until in self._read_on_until.values()):
            self._follow_languages()
        told: list[LineSaved | LiveLine | LiveLineEnded | VoiceChanged | VoiceNamed] = []
        renamed: list[int] = []
        # Lines saved before are changed before the lines saved now are added, which the Transcript gives in the
        # voice they have now.
        for moved in change.voices_changed:
            lines = [
                number
                for number, line in enumerate(self._lines)
                if line.voice == moved.was and (isinstance(moved, VoicesMerged) or line.live_line in moved.lines)
            ]
            renamed += lines
            for number in lines:
                self._lines[number] = dataclasses.replace(self._lines[number], voice=moved.voice)
                self._saved[number] = dataclasses.replace(self._saved[number], voice=moved.voice)
            told.append(VoiceChanged(moved.was, moved.voice, tuple(lines)))
            if isinstance(moved, VoicesMerged):
                self._names.pop(moved.was, None)
        for named in change.names:
            self._names[named.voice] = named.name
            told.append(VoiceNamed(named.voice, named.name))
        for voice in change.enrolled:
            self._voices.keep(group_voices.EnrolledVoice(voice.id, voice.name, voice.voiceprint))
        for forgotten in change.forgotten:
            self._voices.forget(forgotten)
        self._lines.extend(change.saved)
        for live in change.live:
            self._live[live.id] = LiveLine(live.id, _texts(live.final), live.provisional, live.said_at)
            told.append(self._live[live.id])
        for ended in change.ended:
            del self._live[ended]
            told.append(LiveLineEnded(ended))
        for line in change.saved:
            self._live.pop(line.live_line, None)
            sent = _line_sent(len(self._saved), line)
            self._saved.append(sent)
            told.append(sent)
        for message in told:
            for phone in self._phones:
                phone.tell(message)
        rebuilt: dict[str, list[int]] = {}
        for moved in change.voices_changed:
            given = (
                self._bubbles.merged(moved.was, moved.voice)
                if isinstance(moved, VoicesMerged)
                else self._bubbles.moved(moved.was, moved.voice, moved.lines)
            )
            for language, bubbles in given.items():
                rebuilt.setdefault(language, []).extend(bubbles)
        # Then every Phone is told which Saved lines each move renamed, and which Bubbles in its Target language it
        # made one, each sent again just before, so it marks what changed for a moment.
        if renamed or rebuilt:
            for phone, reads_in in self._phones.items():
                made_one = () if reads_in is None else rebuilt.get(reads_in, ())
                phone.tell(Corrected(tuple(renamed), tuple(dict.fromkeys(made_one))))
        # A line saved now is said before any Live line changed now.
        self._bubbles.heard(
            [
                *(_saved_speech(line) for line in change.saved),
                *(_live_speech(live) for live in change.live),
                *(Speech.ended(ended) for ended in change.ended),
            ],
            # With no Phone left to hear, nothing more of anyone's speech can arrive.
            min(self._heard_to.values(), default=math.inf),
        )

    def _follow_languages(self) -> None:
        # Hears and reads from now on in the languages of the Phones here, and reads in those of the Phones just gone.
        source = frozenset(speaks for speaks in self._phones.values() if speaks in self._speakable)
        if source != self._source_languages:
            self._source_languages = source
            self._transcript.hear_in(source)
            self._bubbles.speak(source)
        here = frozenset(reads for reads in self._phones.values() if reads is not None)
        now = self._clock.now()
        self._read_on_until = {reads: until for reads, until in self._read_on_until.items() if now < until}
        self._bubbles.read_in(here | self._read_on_until.keys(), kept=frozenset(self._read_by_those_gone))

    def _tell_languages(self, changed: Phone, change: SessionChange, language: str | None) -> None:
        # Each Phone is told the Source languages, as the Phone `changed` joined, left or chose `language`.
        in_order = tuple(code for code in languages.readable() if code in self._source_languages)
        for phone in self._phones:
            phone.tell(SessionLanguages(in_order, len(self._phones), change, language, phone is changed))

    def _bubble_changed(self, language: str, bubble: BubbleNow | BubbleGone) -> None:
        if self._bubble_watched is not None:
            self._bubble_watched(language, bubble)
        for phone, reads_in in self._phones.items():
            if reads_in == language and bubble.id not in self._passed_over.get(phone, frozenset()):
                phone.tell(bubble_sent(bubble))


def _saved_speech(line: SavedLine) -> Speech:
    """The Saved line `line` as Bubbles are handed it."""
    return Speech(
        line=line.live_line,
        voice=line.voice,
        said_at=line.words[0].start,
        words=_texts(line.words),
        final=len(line.words),
        saved=True,
        ends_at=line.words[-1].end,
        final_spans=_spans(line.words),
    )


def _live_speech(live: LiveLineHeard) -> Speech:
    """The Live line `live`, as it is now, as Bubbles are handed it."""
    return Speech(
        line=live.id,
        voice=live.voice,
        said_at=live.said_at,
        words=(*_texts(live.final), *live.provisional),
        final=len(live.final),
        saved=False,
        ends_at=live.ends_at,
        final_spans=_spans(live.final),
    )


class _Timed(Protocol):
    @property
    def start(self) -> float: ...
    @property
    def end(self) -> float: ...


def _spans(words: Iterable[_Timed]) -> tuple[tuple[float, float], ...]:
    """When each of `words` was said, from its start to its end on the session's clock."""
    return tuple((word.start, word.end) for word in words)


def bubble_sent(bubble: BubbleNow | BubbleGone) -> Bubble | BubbleEnded:
    """`bubble`'s change as a Phone is sent it."""
    match bubble:
        case BubbleNow(id, voice, translated, partial, heard, speaking, not_translated):
            return Bubble(
                id,
                _NO_VOICE if voice is None else voice,
                translated,
                partial,
                heard,
                speaking,
                not_translated,
            )
        case BubbleGone(id):
            return BubbleEnded(id)


def _line_sent(number: int, line: SavedLine) -> LineSaved:
    """`line`, the `number`th Saved line, as Phones are sent it."""
    return LineSaved(number, line.voice, _texts(line.words), line.words[0].start, line.live_line)


def _texts(words: Iterable[transcript.Word]) -> tuple[str, ...]:
    """Each of `words`' text, in order."""
    return tuple(word.text for word in words)
