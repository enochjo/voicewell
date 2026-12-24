"""The fake of a session's port to the Front desk, for a session's tests."""

from voicewell.shared.desk_link import EnrolledVoice, Orders, SessionNow, VoiceForgotten


class FakeFrontDesk:
    """A Front desk that answers while `reachable`, with `orders`, and keeps each call it answered in `heard`. `voices_kept`
    holds the Group's Enrolled voices by id: changing it is changing them elsewhere."""

    def __init__(self) -> None:
        self.reachable = True
        self.orders = Orders(credits_low=False, end=False)
        self.heard: list[SessionNow] = []
        self.voices_kept: dict[str, EnrolledVoice] = {}
        # Each voice as the session last read or kept it, by its id.
        self._known: dict[str, EnrolledVoice] = {}

    async def call_in(self, now: SessionNow) -> Orders | None:
        if not self.reachable:
            return None
        self.heard.append(now)
        return self.orders

    async def voices(self) -> tuple[EnrolledVoice, ...] | None:
        if not self.reachable:
            return None
        self._known = dict(self.voices_kept)
        return tuple(self.voices_kept.values())

    async def keep_voice(self, voice: EnrolledVoice) -> EnrolledVoice | VoiceForgotten | None:
        return self._changed(voice.id, voice)

    async def forget_voice(self, voice_id: str) -> EnrolledVoice | VoiceForgotten | None:
        return self._changed(voice_id, None)

    def _changed(self, voice_id: str, to: EnrolledVoice | None) -> EnrolledVoice | VoiceForgotten | None:
        if not self.reachable:
            return None
        if self.voices_kept.get(voice_id) == self._known.get(voice_id):
            if to is None:
                self.voices_kept.pop(voice_id, None)
            else:
                self.voices_kept[voice_id] = to
        now = self.voices_kept.get(voice_id)
        if now is None:
            return VoiceForgotten()
        self._known[voice_id] = now
        return now
