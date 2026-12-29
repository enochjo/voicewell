from array import array

from voicewell.session.ids import AudioKey
from voicewell.session.listener import RecordingId
from voicewell.session.messages import TappedToRecord

__all__ = ["Taps"]


class TappedRecording:
    def __init__(self, recording: RecordingId, tapped: TappedToRecord) -> None:
        self.id = recording
        self._tapped = tapped
        self._samples: int | None = None
        self._taken = 0

    @property
    def is_whole(self) -> bool:
        return self._samples is not None and self._taken >= self._samples

    def ends_at(self, next_tap: TappedToRecord) -> None:
        self._samples = max(0, round((next_tap.at - self._tapped.at) * self._tapped.rate))

    def takes(self, sound: array[int]) -> array[int]:
        before, self._taken = self._taken, self._taken + len(sound)
        return sound if self._samples is None else sound[: max(0, self._samples - before)]


class Taps:
    def __init__(self) -> None:
        self._last: dict[AudioKey, TappedRecording | None] = {}

    def let_in(self, audio_key: AudioKey) -> None:
        self._is_last(audio_key, None)

    def tapped(self, tapped: TappedToRecord) -> TappedRecording | None:
        if tapped.audio_key not in self._last:
            return None
        last = self._last[tapped.audio_key]
        if last is not None:
            last.ends_at(tapped)
        recording = TappedRecording(RecordingId(tapped.audio_key, 1 if last is None else last.id.number + 1), tapped)
        self._is_last(tapped.audio_key, recording)
        return recording

    def _is_last(self, audio_key: AudioKey, recording: TappedRecording | None) -> None:
        self._last[audio_key] = recording
