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
            to = local.ended[-1].stretch[1]
            recent = [turn for turn in local.ended if turn.stretch[1] > to - _RECENT_SECONDS]
            before = [turn.pooled for turn in local.ended if turn.stretch[1] <= to - _RECENT_SECONDS]
            if not before:
                continue
            speech = Pooled.together(turn.pooled for turn in recent)
            assert local.voice is not None, "a Local speaker is given a voice at the beat it is first heard"
            heard = {local.voice: Pooled.together(before)}
            heard |= {voice: pooled for voice, pooled in self._voices.heard() if voice != local.voice}
            chances = self._decision.chances(speech, heard)
            likeliest = max(chances, key=chances.__getitem__)
            was, self._drifting[local] = self._drifting.get(local, False), likeliest != local.voice
            if self._drifting[local] and not was:
                sounds_like = None if likeliest is None else called(likeliest)
                since = recent[0].stretch[0]
                self._watcher.saw(
                    SpeakerDrifted(
                        local.phone, local.speaker, since, to, sounds_like, chances[likeliest], chances[local.voice]
                    )
                )
