from collections.abc import Callable, Mapping, Sequence
from functools import partial

from voicewell.session.asks import Asks
from voicewell.shared.desk_link import EnrolledVoice, VoiceForgotten, VoiceId

_SAVE_AGAIN_SECONDS = 5


class GroupVoices:
    def __init__(
        self,
        read: Sequence[EnrolledVoice],
        asks: Asks,
        changed_elsewhere: Callable[[VoiceId, EnrolledVoice | None], None],
    ) -> None:
        self._remembered = {voice.id: voice for voice in read}
        self._asks = asks
        self._changed_elsewhere = changed_elsewhere
        self._unsaved: set[VoiceId] = set()
        self._saving = False

    @property
    def all_saved(self) -> bool:
        return not self._saving and not self._unsaved

    def follow(self, remembered: Mapping[VoiceId, EnrolledVoice]) -> None:
        self._unsaved |= {voice_id for voice_id, _ in remembered.items() ^ self._remembered.items()}
        self._remembered = dict(remembered)
        if not self._saving:
            self._save_next()

    def _save_next(self) -> None:
        self._saving = bool(self._unsaved)
        if not self._saving:
            return
        voice_id = self._unsaved.pop()
        voice = self._remembered.get(voice_id)
        if voice is None:
            self._asks.forget_voice(voice_id, partial(self._answered, voice_id, asked=VoiceForgotten()))
        else:
            self._asks.keep_voice(voice, partial(self._answered, voice_id, asked=voice))

    def _answered(
        self,
        voice_id: VoiceId,
        answer: EnrolledVoice | VoiceForgotten | None,
        *,
        asked: EnrolledVoice | VoiceForgotten,
    ) -> None:
        if answer is None:
            self._unsaved.add(voice_id)
            self._asks.after(_SAVE_AGAIN_SECONDS, self._save_next)
            return
        if answer != asked:
            self._unsaved.discard(voice_id)
            self._took_over(voice_id, None if isinstance(answer, VoiceForgotten) else answer)
        self._save_next()

    def _took_over(self, voice_id: VoiceId, voice: EnrolledVoice | None) -> None:
        self._remembered.pop(voice_id, None)
        if voice is not None:
            self._remembered[voice_id] = voice
        self._changed_elsewhere(voice_id, voice)
