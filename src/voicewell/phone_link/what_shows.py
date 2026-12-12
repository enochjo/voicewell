"""What a Phone shows from the lines and Bubbles it is sent. The Bubbles rule is stated once for both halves of the
Phone link; the lines rule is the Stand-in Phone's alone, kept for the Bench."""

from collections.abc import Iterable

import dataclasses

from voicewell.phone_link.messages import Bubble, BubbleEnded, LineSaved, LiveLine, LiveLineEnded, VoiceChanged

# A line a Phone shows: a Saved line, or a Live line still being heard.
type LineShown = LineSaved | LiveLine
# A message about a line a Phone is sent.
type LineSent = LineShown | LiveLineEnded | VoiceChanged


def lines_shown(received: Iterable[LineSent]) -> tuple[LineShown, ...]:
    """The lines a Phone shows, from every line message it was sent so far, `received`, in the order they arrived:
    each Saved line replacing any Saved line that arrived before it with its id, and the Live line it names; each Live
    line replacing any Live line that arrived before it with its id, until its Saved line replaces it or it ends; and
    each voice change crediting every Saved line that arrived before it in one voice to another. All are in the order
    said, and lines said at the same moment Saved lines first, each kind in the order of its ids. The Stand-in Phone
    keeps them by it for the Bench, though the Phone page shows Bubbles alone."""
    saved: dict[int, LineSaved] = {}
    live: dict[int, LiveLine] = {}
    for line in received:
        match line:
            case LineSaved():
                saved[line.id] = line
                live.pop(line.live_line, None)
            case LiveLine():
                live[line.id] = line
            case LiveLineEnded():
                live.pop(line.id, None)
            case VoiceChanged(was, voice):
                saved = {
                    number: dataclasses.replace(one, voice=voice) if one.voice == was else one
                    for number, one in saved.items()
                }
    shown: list[LineShown] = [*saved.values(), *live.values()]
    return tuple(sorted(shown, key=lambda line: (line.said_at, isinstance(line, LiveLine), line.id)))


def bubbles_shown(received: Iterable[Bubble | BubbleEnded]) -> tuple[Bubble, ...]:
    """The Bubbles a Phone shows, from every Bubble message it was sent so far, `received`, in the order they arrived:
    each Bubble replacing any that arrived before it with its id, until it ends, in the order their ids first arrived.
    The Phone page's pure piece and the Stand-in Phone both show by it; the browser half is generated from it."""
    shown: dict[int, Bubble] = {}
    for bubble in received:
        match bubble:
            case Bubble():
                shown[bubble.id] = bubble
            case BubbleEnded():
                del shown[bubble.id]
    return tuple(shown.values())
