from dataclasses import replace

from voicewell.session.phones.messages import (
    Bubble,
    BubbleGone,
    HostsCredits,
    LetIn,
    SessionEnded,
    SessionLanguages,
    ToPhone,
    VoiceJoined,
    VoiceNamed,
    VoicesNotRead,
)
from voicewell.shared.wire import read_exactly


class Screen:
    def __init__(self) -> None:
        self.audio_key = ""
        self.names: dict[int, str] = {}
        self.ended = False
        self._bubbles: dict[int, Bubble] = {}

    @property
    def bubbles(self) -> tuple[Bubble, ...]:
        return tuple(self._bubbles.values())

    def follow(self, text: str) -> ToPhone:
        message = read_exactly(text, ToPhone)
        assert message is not None, f"a Phone page can't read {text}"
        assert self.audio_key or isinstance(message, LetIn), f"the session told a Phone {text} before letting it in"
        match message:
            case LetIn(audio_key):
                self.audio_key = audio_key
            case Bubble() as bubble:
                self._bubbles[bubble.id] = bubble
            case BubbleGone(bubble_id):
                del self._bubbles[bubble_id]
            case VoiceJoined(voice, into):
                self._bubbles |= {each.id: replace(each, voice=into) for each in self.bubbles if each.voice == voice}
            case VoiceNamed(voice, name):
                self.names[voice] = name
            case SessionEnded():
                self.ended = True
            case SessionLanguages() | VoicesNotRead() | HostsCredits():
                pass
        return message
