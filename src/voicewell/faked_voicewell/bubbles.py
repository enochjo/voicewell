from collections.abc import MutableMapping

from voicewell.session.phones.messages import (
    Bubble,
    BubbleGone,
    Corrected,
    HostsCredits,
    LetIn,
    SessionEnded,
    SessionLanguages,
    ToPhone,
    VoiceNamed,
    VoicesNotRead,
)


def follow_bubbles(bubbles: MutableMapping[int, Bubble], message: ToPhone) -> None:
    match message:
        case Bubble() as bubble:
            bubbles[bubble.id] = bubble
        case BubbleGone(bubble_id):
            del bubbles[bubble_id]
        case Corrected(changed, gone):
            bubbles.update({bubble.id: bubble for bubble in changed})
            for bubble_id in gone:
                bubbles.pop(bubble_id, None)
        case LetIn() | VoiceNamed() | SessionLanguages() | VoicesNotRead() | HostsCredits() | SessionEnded():
            pass
