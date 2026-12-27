from collections.abc import MutableMapping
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


def follow_bubbles(bubbles: MutableMapping[int, Bubble], message: ToPhone) -> None:
    match message:
        case Bubble() as bubble:
            bubbles[bubble.id] = bubble
        case BubbleGone(bubble_id):
            del bubbles[bubble_id]
        case VoiceJoined(voice, into):
            bubbles.update({each.id: replace(each, voice=into) for each in bubbles.values() if each.voice == voice})
        case LetIn() | VoiceNamed() | SessionLanguages() | VoicesNotRead() | HostsCredits() | SessionEnded():
            pass
