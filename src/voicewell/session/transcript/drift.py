from collections.abc import Callable, Iterable

from voicewell.session.transcript.events import SpeakerDrifted, VoiceThen
from voicewell.session.transcript.local_speakers import LocalSpeaker
from voicewell.session.transcript.voice_decision import Pooled, VoiceDecisionNumbers
from voicewell.session.transcript.voices import Voices
from voicewell.session.watcher import Watcher

_RECENT_SECONDS = 30.0


class DriftWatch:
    def __init__(self, decision: VoiceDecisionNumbers, voices: Voices, watcher: Watcher[SpeakerDrifted]) -> None:
        self._decision = decision
        self._voices = voices
        self._watcher = watcher
        self._ended: dict[LocalSpeaker, int] = {}
        self._drifting: dict[LocalSpeaker, bool] = {}

    def watch(self, locals_: Iterable[LocalSpeaker], called: Callable[[int], VoiceThen]) -> None:
        for local in locals_:
            if len(local.ended) == self._ended.get(local, 0):
                continue
            self._ended[local] = len(local.ended)
            to = local.ended[-1][0][1]
            recent = [(turn, pooled) for turn, pooled in local.ended if turn[1] > to - _RECENT_SECONDS]
            before = [pooled for turn, pooled in local.ended if turn[1] <= to - _RECENT_SECONDS]
            if not before:
                continue
            speech = Pooled.together(pooled for _, pooled in recent)
            others = [(voice, heard) for voice, heard in self._voices.heard() if voice != local.voice]
            heard = [Pooled.together(before), *(heard for _, heard in others)]
            likeliest, chance = self._decision.likeliest(speech, heard)
            was, self._drifting[local] = self._drifting.get(local, False), likeliest != 0
            if self._drifting[local] and not was:
                _, chances = self._decision.chances(speech, heard)
                sounds_like = None if likeliest is None else called(others[likeliest - 1][0])
                since = recent[0][0][0]
                self._watcher.saw(
                    SpeakerDrifted(local.phone, local.speaker, since, to, sounds_like, chance, its_own=chances[0])
                )
