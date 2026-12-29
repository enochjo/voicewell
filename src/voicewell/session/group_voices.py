from collections.abc import Callable, Mapping, Sequence
from functools import partial

from voicewell.session.asks import Asks
from voicewell.session.voice_saving_life import (
    IsAsked,
    IsKeptAs,
    IsRemembered,
    VoiceSaving,
    VoiceSavingHappening,
    after,
    begun,
    is_asked_for,
    is_saved,
    voice_in,
)
from voicewell.shared.desk_link import EnrolledVoice, VoiceAnswer, VoiceId
from voicewell.shared.tasks import Failed

_SAVE_AGAIN_SECONDS = 5


class GroupVoices:
    def __init__(
        self,
        read: Sequence[EnrolledVoice],
        asks: Asks,
        changed_elsewhere: Callable[[VoiceId, EnrolledVoice | None], None],
    ) -> None:
        self._voices: dict[VoiceId, VoiceSaving] = {voice.id: begun(voice) for voice in read}
        self._asks = asks
        self._changed_elsewhere = changed_elsewhere

    @property
    def all_saved(self) -> bool:
        return all(is_saved(voice) for voice in self._voices.values())

    def follow(self, remembered: Mapping[VoiceId, EnrolledVoice]) -> None:
        for voice_id in (*self._voices, *remembered):
            self._happens(voice_id, IsRemembered(remembered.get(voice_id, "forgotten")))
        if not any(is_asked_for(voice) for voice in self._voices.values()):
            self._save_next()

    def _happens(self, voice_id: VoiceId, happened: VoiceSavingHappening) -> None:
        now = after(self._voices.get(voice_id), happened)
        if now is not None:
            self._voices[voice_id] = now

    def _save_next(self) -> None:
        unsaved = [voice_id for voice_id, voice in self._voices.items() if not is_saved(voice)]
        if not unsaved:
            return
        voice_id = min(unsaved, key=lambda each: is_asked_for(self._voices[each]))
        voice = voice_in(self._voices[voice_id])
        self._happens(voice_id, IsAsked())
        answered = partial(self._answered, voice_id, asked=voice)
        if voice == "forgotten":
            self._asks.forget_voice(voice_id, answered)
        else:
            self._asks.keep_voice(voice, answered)

    def _answered(self, voice_id: VoiceId, answer: VoiceAnswer | Failed, *, asked: VoiceAnswer) -> None:
        if isinstance(answer, Failed):
            self._asks.after(_SAVE_AGAIN_SECONDS, self._save_next)
            return
        if answer != asked:
            self._changed_elsewhere(voice_id, None if answer == "forgotten" else answer)
        self._happens(voice_id, IsKeptAs(answer))
        self._save_next()
