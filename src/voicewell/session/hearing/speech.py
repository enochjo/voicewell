from collections.abc import Callable, Sequence
from dataclasses import dataclass

from voicewell.session.hearing.phrases import News, PhrasesInARecording
from voicewell.session.hearing.sound import Sound
from voicewell.session.hearing.talk import Talk
from voicewell.session.hearing.talked import Talked, WhoTalked
from voicewell.session.ids import PhraseId
from voicewell.session.listener import Piece, Streaming, Word

_HEARD_AGAIN_SECONDS = 1.5
_HEARD_AT_ONCE_SECONDS = 20.0
_RESTS_SECONDS = 0.3
_KEPT_BEFORE_SECONDS = 3.0


@dataclass(frozen=True)
class WordsWanted:
    sound: Piece
    first: int
    heard_to: int
    rests: bool
    stops_before: int


@dataclass(frozen=True)
class Stopped:
    news: News
    given_back: WhoTalked


class Speech:
    def __init__(self, sound: Sound, streaming: Streaming, *, new: Callable[[], PhraseId]) -> None:
        self._sound = sound
        self._streaming = streaming
        self.talk = Talk(streaming)
        self._phrases = PhrasesInARecording(streaming, self.talk, quietest=sound.quietest, new=new)
        self.talked = Talked(sound, self.talk, self._phrases, streaming=streaming)
        self._words_heard_to = 0
        self._stops = 0
        self.is_stalled = False

    @property
    def sure_to(self) -> float:
        return self._sound.time(self._phrases.sure_to if self.goes_on else self.talk.end)

    @property
    def goes_on(self) -> bool:
        return self._phrases.is_open or bool(self.talk.is_on(range(self._phrases.sure_to, self.talk.end)).any())

    def takes(self, who: WhoTalked, *, already_heard_by: Sequence[Talked], lined_up_beside: Talked | None) -> None:
        if lined_up_beside is not None and self.talk.talks(who.chances):
            self._sound.line_up(range(who.first, who.first + len(who.chances)), beside=lined_up_beside.sound)
        for other in already_heard_by:
            who = self.talked.without_what(other, who)
        self.talk.hears(who.chances, first=who.first)

    def rested(self) -> News | None:
        is_news = self.talk.end > self._words_heard_to or (self.is_stalled and self.goes_on)
        talks_on = self.talk.is_on(range(self._words_heard_to, self.talk.end)).any() or not self._rests_at(
            self.talk.end
        )
        if not is_news or talks_on:
            return None
        self._words_heard_to = self.talk.end
        return self._phrases.nobody_talks_until(self.talk.end)

    def words_wanted(self, *, can_wait: bool) -> WordsWanted | None:
        since = self._phrases.sure_to
        on = self.talk.is_on(range(since, self.talk.end)).nonzero()[:, 0]
        if not len(on):
            return None
        first = max(0, since + int(on[0]) - self._streaming.frames(_HEARD_AGAIN_SECONDS))
        heard_to = min(self.talk.end, first + self._streaming.frames(_HEARD_AT_ONCE_SECONDS))
        rests = self._rests_at(heard_to)
        known = self._streaming.frames_per_step if can_wait and not rests else 0
        if heard_to <= self._words_heard_to + known:
            return None
        sound = self._sound.piece(range(first, heard_to + self._streaming.frames_ahead))
        return WordsWanted(sound, first, heard_to, rests, self._stops)

    def _rests_at(self, frame: int) -> bool:
        is_over = self.is_stalled or (self.talked.ends is not None and frame >= self.talked.ends)
        return is_over or not self.talk.is_on(range(frame - self._streaming.frames(_RESTS_SECONDS), frame)).any()

    def hears(self, wanted: WordsWanted, words: Sequence[Word]) -> News | None:
        if wanted.stops_before != self._stops:
            return None
        self._words_heard_to = wanted.heard_to
        by = self._streaming.seconds(wanted.first) - wanted.sound.starts_at
        return self._phrases.hears([word.later_by(by) for word in words], heard_to=wanted.heard_to, rests=wanted.rests)

    def stops(self) -> Stopped:
        self._stops += 1
        news, sure_to = self._phrases.stops(), self._phrases.sure_to
        self._words_heard_to = min(self._words_heard_to, sure_to)
        return Stopped(news, WhoTalked(sure_to, self.talk.gives_back(since=sure_to)))

    @property
    def past(self) -> float:
        return self._sound.time(min(self._phrases.past, self.talk.end))

    def forget_before(self, since: float, *, still_to_hear: int) -> None:
        before = self._streaming.frames(_KEPT_BEFORE_SECONDS)
        loudness_before = self._sound.frame(since) - before
        needed = min(self._phrases.past, still_to_hear) - self._streaming.frames(_HEARD_AGAIN_SECONDS) - before
        self._sound.forget_before(needed, loudness_before=loudness_before)
        self.talk.forget_before(loudness_before)
