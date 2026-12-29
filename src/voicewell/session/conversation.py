import logging
from collections.abc import Mapping, Sequence

from voicewell.session.asks import Asks
from voicewell.session.captions import Captions
from voicewell.session.group_voices import GroupVoices
from voicewell.session.ids import TurnId
from voicewell.session.phones import Phones
from voicewell.session.session_life import Ends, SessionStands, after, begun, is_over
from voicewell.session.turns import Turns
from voicewell.session.voices import Voices
from voicewell.shared.desk_link import EnrolledVoice, Orders, SessionOrder, VoiceId
from voicewell.shared.tasks import Failed

__all__ = ["Conversation"]

log = logging.getLogger(__name__)


class Conversation:
    def __init__(self, order: SessionOrder, enrolled: Sequence[EnrolledVoice] | Failed, asks: Asks) -> None:
        self._now: SessionStands = begun()
        self._asks = asks
        self.voices_read = not isinstance(enrolled, Failed)
        self._group_voices: GroupVoices | None = None
        if isinstance(enrolled, Failed):
            voices = Voices((), new_voice_id=asks.new_voice_id, tell=self._told_who_is_who)
            log.error("The Group's Enrolled voices couldn't be read, so none is recognised or remembered")
        else:
            voices = Voices(enrolled, new_voice_id=asks.new_voice_id, tell=self._told_who_is_who)
            self._group_voices = GroupVoices(enrolled, asks, voices.changed_elsewhere)
        self.turns = Turns(asks, voices, tell=self._turn_changed)
        self._captions = Captions(asks, self.turns, self)
        self.phones = Phones(order, self._captions, voices, asks=asks, session=self)

    @property
    def all_saved(self) -> bool:
        return self._group_voices is None or self._group_voices.all_saved

    def ordered(self, orders: Orders) -> None:
        self.phones.credits_are(low=orders.credits_low)
        if orders.end:
            self.end()

    @property
    def is_over(self) -> bool:
        return is_over(self._now)

    def end(self) -> None:
        before, self._now = self._now, after(self._now, Ends())
        if not is_over(before):
            self._asks.leave()
            self._captions.end()
            self.phones.bring_up_to_date()

    def _turn_changed(self, turn: TurnId) -> None:
        self._captions.changed(turn)

    def _told_who_is_who(self, remembered: Mapping[VoiceId, EnrolledVoice]) -> None:
        self.phones.bring_up_to_date()
        if self._group_voices is not None:
            self._group_voices.follow(remembered)
