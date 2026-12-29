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
_TAB = "voicewell.front_desk.credits.tab_life"
_NOBODY_MAKES_ONE = (
    "nothing makes one any more. A row saved before a session's Stage said this holds it, and stage_saved leads it on as "
    "it is read. It goes once no such row can be left"
)
_SAVED_SO = (
    "rows in the live database hold it by this name, and only the Charged event sets it, from the minutes that are left. A new "
    "one is refused"
)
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
    ("blanks", "voicewell.session.messages: bubble.caption"): _READ_BY_OLDER_PAGES,
    ("failures", "voicewell.session.connections: (WebSocketDisconnect, WebSocketDisconnected)"): (
        "a Phone that goes is how every connection ends, and whoever let it in lets it go in its finally, so there is "
        "nobody left to tell"
    ),
    ("saved", "voicewell.session.voices: SaidBySomeone"): (
        "a voice's number is drawn for a turn still being said, and one drawn for a turn already told whose it is would be "
        "a number that nobody has"
    ),
    ("states", f"{_LIFE}.saved: saved.got_to"): _NOBODY_MAKES_ONE,
    ("states", f"{_LIFE}.stages.SettingUp"): _NOBODY_MAKES_ONE,
    ("states", f"{_LIFE}.stages.Live.credits_low"): _SAVED_SO,
    ("states", f"{_LIFE}.stages.Live: credits_low is settled"): _SAVED_SO,
    **{
        ("states", f"{_LIFE}.stages.{kind}: {held} may be missing"): _OVER_FOR_ANY_REASON
        for kind in ("Over", "Gone")
        for held in ("why", "cost")
    },
    **{
        ("states", f"{_LIFE}.stages.{kind}: not_listed_since may be missing"): (
            "RunPod may leave a GPU out of its list however far its session has got, so a record of each would double every one "
            "of these Stages and rule nothing out"
        )
        for kind in ("Booting", "Loading", "NearlyReady", "Live")
    },
    **{
        ("states", f"voicewell.session.caption_life.{kind}: last may be missing"): (
            "the words a reader sees until new ones come are the same whatever is asked for, and at first there are none"
        )
        for kind in ("NotAsked", "OnItsWay", "CameToNothing", "WantedAnew")
    },
    ("states", f"{_TAB}.OpenTab.out_of_credits"): _SAVED_SO,
    ("states", f"{_TAB}.Receipt.out_of_credits"): _SAVED_SO,
    ("states", "voicewell.session.messages.Bubble.progress"): (
        "a Bubble is what a Phone was sent, held only to send what differs, and Phones read this word on the wire"
    ),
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
        "go. Only orders() in front_desk/sessions/life/what_follows.py makes one, and it never says both"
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
