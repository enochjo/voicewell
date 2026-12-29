from voicewell.session.ids import TurnId, VoiceNumber
from voicewell.session.messages import (
    Bubble,
    BubbleGone,
    CaughtUp,
    HostsCredits,
    LanguagesChanged,
    LetIn,
    PeopleHere,
    SaidBy,
    SessionEnded,
    ToPhone,
    VoiceNamed,
    VoicesNotRead,
)
from voicewell.shared.wire import read_exactly


class Screen:
    def __init__(self) -> None:
        self._audio_key: str | None = None
        self.said_by: dict[TurnId, VoiceNumber | None] = {}
        self.names: dict[VoiceNumber, str] = {}
        self.ended = False
        self._bubbles: dict[TurnId, Bubble] = {}

    @property
    def audio_key(self) -> str:
        assert self._audio_key is not None, "no session has let this Phone in"
        return self._audio_key

    @property
    def bubbles(self) -> tuple[Bubble, ...]:
        return tuple(self._bubbles.values())

    def follow(self, text: str) -> ToPhone:
        message = read_exactly(text, ToPhone)
        assert message is not None, f"a Phone page can't read {text}"
        assert self._audio_key is not None or isinstance(message, LetIn), (
            f"the session told a Phone {text} before letting it in"
        )
        match message:
            case LetIn(audio_key):
                self._audio_key = audio_key
            case Bubble() as bubble:
                self._bubbles[bubble.id] = bubble
            case BubbleGone(bubble_id):
                self._bubbles.pop(bubble_id, None)
            case SaidBy(voice, bubbles):
                self.said_by |= dict.fromkeys(bubbles, voice)
            case VoiceNamed(voice, name):
                self.names[voice] = name
            case SessionEnded():
                self.ended = True
            case CaughtUp() | PeopleHere() | LanguagesChanged() | VoicesNotRead() | HostsCredits():
                pass
        return message
