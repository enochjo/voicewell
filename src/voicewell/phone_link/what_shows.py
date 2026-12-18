"""What a Phone shows from the lines and Bubbles it is sent. The Bubbles rule is stated once for both halves of the
Phone link; the lines rule is the Stand-in Phone's alone, kept for the Benchmark."""

from collections.abc import Iterable

import dataclasses

from voicewell.phone_link.messages import Bubble, BubbleEnded, LineSaved, LiveLine, LiveLineEnded, VoiceChanged

# A line a Phone shows: a Saved line, or a Live line still being heard.
type LineShown = LineSaved | LiveLine
# A message about a line a Phone is sent.
type LineSent = LineShown | LiveLineEnded | VoiceChanged


def lines_shown(received: Iterable[LineSent]) -> tuple[LineShown, ...]:
    """The lines a Phone shows from every line message it was sent so far, in the order they arrived. They are in the
    order said; among lines said at the same moment, Saved lines come first, each kind in the order of its ids."""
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
            case VoiceChanged(was, voice, lines):
                saved = {
                    number: dataclasses.replace(one, voice=voice) if one.voice == was and number in lines else one
                    for number, one in saved.items()
                }
    shown: list[LineShown] = [*saved.values(), *live.values()]
    return tuple(sorted(shown, key=lambda line: (line.said_at, isinstance(line, LiveLine), line.id)))


def bubbles_shown(received: Iterable[Bubble | BubbleEnded]) -> tuple[Bubble, ...]:
    """The Bubbles a Phone shows from every Bubble message it was sent so far, in the order they arrived: each until it
    ends, in the order their ids first arrived."""
    shown: dict[int, Bubble] = {}
    for bubble in received:
        match bubble:
            case Bubble():
                shown[bubble.id] = bubble
            case BubbleEnded():
                del shown[bubble.id]
    return tuple(shown.values())
