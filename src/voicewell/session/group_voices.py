from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import partial

from voicewell.session.asks import Asks
from voicewell.shared.desk_link import EnrolledVoice, VoiceAnswer, VoiceId
from voicewell.shared.tasks import Failed

_SAVE_AGAIN_SECONDS = 5


@dataclass(frozen=True)
class _Voice:
    remembered: VoiceAnswer
    kept: VoiceAnswer | None

    @property
    def is_saved(self) -> bool:
        return self.kept == self.remembered


_NEVER_KEPT = _Voice("forgotten", "forgotten")


class GroupVoices:
    def __init__(
        self,
        read: Sequence[EnrolledVoice],
        asks: Asks,
        changed_elsewhere: Callable[[VoiceId, EnrolledVoice | None], None],
    ) -> None:
        self._voices = {voice.id: _Voice(voice, voice) for voice in read}
        self._asks = asks
        self._changed_elsewhere = changed_elsewhere
        self._saving = False

    @property
    def all_saved(self) -> bool:
        return all(voice.is_saved for voice in self._voices.values())

    def follow(self, remembered: Mapping[VoiceId, EnrolledVoice]) -> None:
        for voice_id in (*self._voices, *remembered):
            before = self._voices.get(voice_id, _NEVER_KEPT)
            self._is_now(voice_id, replace(before, remembered=remembered.get(voice_id, "forgotten")))
        if not self._saving:
            self._save_next()

    def _is_now(self, voice_id: VoiceId, voice: _Voice) -> None:
        self._voices[voice_id] = voice

    def _save_next(self) -> None:
        unsaved = [voice_id for voice_id, voice in self._voices.items() if not voice.is_saved]
        self._saving = bool(unsaved)
        if not unsaved:
            return
        voice_id = min(unsaved, key=lambda each: self._voices[each].kept is None)
        voice = self._voices[voice_id].remembered
        self._is_now(voice_id, _Voice(voice, None))
        answered = partial(self._answered, voice_id, asked=voice)
        if voice == "forgotten":
            self._asks.forget_voice(voice_id, answered)
        else:
            self._asks.keep_voice(voice, answered)

    def _answered(self, voice_id: VoiceId, answer: VoiceAnswer | Failed, *, asked: VoiceAnswer) -> None:
        if isinstance(answer, Failed):
            self._asks.after(_SAVE_AGAIN_SECONDS, self._save_next)
            return
        if answer == asked:
            self._is_now(voice_id, replace(self._voices[voice_id], kept=answer))
        else:
            self._is_now(voice_id, _Voice(answer, answer))
            self._changed_elsewhere(voice_id, None if answer == "forgotten" else answer)
        self._save_next()
