from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Protocol

import httpx2

from voicewell.faked_voicewell.served_at_home import ServedAtHome
from voicewell.front_desk.faked import Line, members_in
from voicewell.front_desk.main import assembled
from voicewell.front_desk.website import asks
from voicewell.hosting.groups import AccountId, Group, Groups
from voicewell.hosting.page_asks import START_SESSION, StartSession
from voicewell.session.messages import EndSession
from voicewell.shared.desk_link import KeepVoice
from voicewell.shared.wire import written
from voicewell.test_front_desk.evening import ANN, BOB, Voicewell, a_key, buys, google_account


class Answers(Protocol):
    def __call__(self, path: str, *, body: str) -> Awaitable[httpx2.Response]: ...


@dataclass(frozen=True)
class Host:
    names: Mapping[str, object]
    happenings: Mapping[str, Callable[[], Awaitable[object]]]
    answer: Answers


def _with_their_voices(groups: Groups, *, trial: Group, book_club: Group) -> Mapping[str, object]:
    groups.change_voice(trial.id, KeepVoice(BOB, based_on=None))
    groups.change_voice(book_club.id, KeepVoice(ANN, based_on=None))
    return {"<Trial>": trial.id, "<Book club>": book_club.id, "<Bob>": BOB.id, "<Ann>": ANN.id}


async def voicewell_stream(v: Voicewell) -> Host:
    sam, sams_other, ida = await v.signed_in("Sam"), await v.signed_in("Sam"), await v.signed_in("Ida")
    trial, book_club = await sam.makes("Trial"), await sam.makes("Book club")
    await ida.makes("Her own")
    (sams, _), (idas,) = members_in(await sam.account()), members_in(await ida.account())
    groups = assembled(v.outside).groups
    groups.join(idas.account, trial.id)
    sams_other.group = ida.group = trial
    for host in ("Sam", "Ida"):
        v.owner_runs("gift", google_account(host).email, "5", "to host with")
    await buys(v, sam, 0)
    idas_key = a_key("Ida's")

    async def says_bob_is_hers() -> None:
        await ida.ask(asks.SAY_WHOSE_VOICE, asks.SayWhoseVoice(ida.sign_in, trial.id, BOB.id, mine=True))

    happenings: dict[str, Callable[[], Awaitable[object]]] = {
        "Ida starts a session with Trial": lambda: ida.starts(idas_key),
        "the session of Ida is ended elsewhere": lambda: ida.ends(idas_key),
        "their other phone starts a session with Trial": lambda: sams_other.starts(a_key("their other phone's")),
        "Ida removes them from Trial": lambda: ida.removes(sams),
        "Ida says the voice of Bob is hers": says_bob_is_hers,
        "Stripe says they paid for $10 of Credits": lambda: buys(v, sam, 1),
    }
    for who in ("this phone", "Ida"):
        happenings |= {
            f"the session of {who} gets a GPU": lambda: v.passes(seconds=60),
            f"the session of {who} goes live": lambda: v.passes(seconds=60),
            f"the session of {who} has its Tab closed": lambda: v.passes(minutes=1),
        }
    return Host(
        {
            "<Sam's sign-in>": sam.sign_in,
            "<Sam's word from Google>": v.google.signed(google_account("Sam")),
            "<Sam>": sams.account,
            "<Ida>": idas.account,
            **_with_their_voices(groups, trial=trial, book_club=book_club),
        },
        happenings,
        lambda path, *, body: Line(v).asks("POST", path=path, body=body, headers={}),
    )


def someones_own_machine(voicewell: ServedAtHome, web: httpx2.AsyncClient) -> Host:
    machine, host = voicewell.machine, AccountId(1)
    trial, book_club = machine.groups.make(host, "Trial"), machine.groups.make(host, "Book club")

    async def answer(path: str, *, body: str) -> httpx2.Response:
        return await web.post(path, content=body)

    async def other_phone_starts() -> None:
        start = StartSession(machine.secret, trial.id, a_key("their other phone's"), None)
        await answer(START_SESSION.path, body=written(start))

    async def is_ended_in_the_room() -> None:
        async with voicewell.someone("this phone").joins(a_key("<their key>"), language="eng_Latn") as phone:
            await phone.says(EndSession())
            await phone.sees_it_end()

    return Host(
        {"<Sam's sign-in>": machine.secret, **_with_their_voices(machine.groups, trial=trial, book_club=book_club)},
        {
            "their other phone starts a session with Trial": other_phone_starts,
            "the session of this phone is ended elsewhere": is_ended_in_the_room,
        },
        answer,
    )
