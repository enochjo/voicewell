from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import PurePath
from typing import override

_READS_A_PLAY = "it reads all that a play holds, to tell whether two plays stand alike, and changes nothing"
_READS_A_FIELD = "each record says which fields it has, and this reads one of those"
_READ_BY_OLDER_PAGES = (
    "a Phone page opened before a deploy refuses a Bubble whose caption is missing, and its reader would see no words "
    "at all until the caption came"
)
_LIFE = "voicewell.front_desk.sessions.life"
_OVER_FOR_ANY_REASON = (
    "it may end before or after its GPU is rented, and by itself or as someone asked, so every pair of the two can "
    "happen, and a record of each would rule nothing out"
)
_SHAPE = "voicewell.test_session.played_orders.shape"
_ACCEPTED: Mapping[tuple[str, str], str] = {
    ("back-doors", f"{_SHAPE}: __closure__"): _READS_A_PLAY,
    ("back-doors", f"{_SHAPE}: __dict__"): _READS_A_PLAY,
    ("back-doors", f"{_SHAPE}: __self__"): _READS_A_PLAY,
    ("back-doors", "voicewell.session.writer.adapter: getattr(answered, language.lower())"): _READS_A_FIELD,
    ("back-doors", "voicewell.shared.settings: getattr(settings, field.name)"): _READS_A_FIELD,
    ("back-doors", "voicewell.shared.wire: getattr(value, name)"): _READS_A_FIELD,
    ("back-doors", "voicewell.shared.wire: vars"): (
        "argparse keeps a command's words nowhere but in the attributes of its namespace, and this is their one reader"
    ),
    ("beside", "closed_accounts"): (
        "a deleted Account's own row goes, name and email with it, so only its number is left to say that money paid for "
        "it late goes back"
    ),
    ("beside", "forgotten_voices"): (
        "each row is a saved VoiceForgotten. The voice's own row must go, name and voiceprint with it, and only "
        "change_voice adds one here, where what_stands says so"
    ),
    ("blanks", "voicewell.session.bubble_life: bubble.caption"): _READ_BY_OLDER_PAGES,
    ("blanks", "voicewell.session.bubble_life: to.caption"): _READ_BY_OLDER_PAGES,
    ("facts", "voicewell.shared.tasks: _running"): (
        "asyncio itself lets go of a task that nobody holds, whoever started it, so this one place holds each until it ends"
    ),
    ("failures", "voicewell.session.connections: (WebSocketDisconnect, WebSocketDisconnected)"): (
        "a Phone that goes is how every connection ends, and whoever let it in lets it go in its finally, so there is "
        "nobody left to tell"
    ),
    ("states", f"{_LIFE}.SettingUp"): (
        "nothing makes one any more. A row saved before a session's Stage said this holds it, and stage_saved in "
        "front_desk/sessions/life.py leads it on as it is read. It goes once no such row can be left"
    ),
    ("states", f"{_LIFE}.Live: not_listed_since, credits_low"): (
        "RunPod may leave a GPU out of its list however much its host has left to pay with, so every pair of the two can "
        "happen, and a record of each would rule nothing out"
    ),
    ("states", f"{_LIFE}.Over: why, cost"): _OVER_FOR_ANY_REASON,
    ("states", f"{_LIFE}.Gone: why, cost"): _OVER_FOR_ANY_REASON,
    ("states", "voicewell.session.messages.Bubble"): (
        "there are no words as heard to show beneath a caption in the language that was spoken, however far along it "
        "is, so every pair of the two can happen"
    ),
    ("unknown", "voicewell.shared.serving: listening[0].getsockname()"): (
        "the standard library leaves the type of a socket's address open, and this one line turns its port into a number"
    ),
    ("tables", "checks.saved_tables"): (
        "it holds the live database's tables, whichever they are, against those the Front desk makes, in two copies of its "
        "own that go when it ends"
    ),
    ("states", "voicewell.shared.desk_link.Orders"): (
        "a session started before a deploy reads both names from the Front desk's answer until it ends, so neither may "
        "go. Only orders() in front_desk/sessions/life.py makes one, and it never says both"
    ),
}


@dataclass(frozen=True)
class Breach:
    rule: str
    path: PurePath
    line: int
    about: str
    says: str

    @override
    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.rule}: {self.says}"


def unless_accepted(breaches: Iterable[Breach]) -> Iterator[str]:
    met = set[tuple[str, str]]()
    for breach in dict.fromkeys(breaches):
        accepted = (breach.rule, breach.about)
        met.add(accepted)
        if accepted not in _ACCEPTED:
            yield str(breach)
    for rule, about in _ACCEPTED.keys() - met:
        yield f"lint/breach.py:1: {rule}: {about} no longer needs its exception. Take it out"
