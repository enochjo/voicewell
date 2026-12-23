"""Where each Phone connection opens, under the Session address, and what a Phone arrives at the session with."""

import dataclasses
import typing
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

# Where a Phone opens its text connection, under the Session address.
TEXT_CONNECTION_PATH = "/phone"
# Where a Phone opens its audio connection, under the Session address.
AUDIO_CONNECTION_PATH = "/phone/audio"
# Where, on the path of its audio connection, a Phone gives the key only it was told, and, if it names itself, its name.
_AUDIO_KEY = "key"
_PHONES_NAME = "phone"


def audio_path(key: str) -> str:
    """Where the one Phone told it opens its audio connection, by `key`, under the Session address."""
    return f"{AUDIO_CONNECTION_PATH}?{urlencode({_AUDIO_KEY: key})}"


def named_audio_path(told: str, name: str) -> str:
    """Where a Phone told the path `told` opens its audio connection to have its Recording named `name`. One named as an
    earlier Recording was is refused."""
    return f"{told}&{urlencode({_PHONES_NAME: name})}"


def read_audio_path(query: Mapping[str, str]) -> tuple[str | None, str | None]:
    """The key and the name a Phone gave, each None if it gave none, from the query of the path it opened its audio
    connection at."""
    return query.get(_AUDIO_KEY), query.get(_PHONES_NAME)


class _Arriving:
    @property
    def path(self) -> str:
        """Where a Phone arriving with this opens its text connection, under the Session address."""
        return f"{TEXT_CONNECTION_PATH}?{urlencode(dataclasses.asdict(typing.cast(Any, self)))}"


@dataclass(frozen=True)
class ArrivalWithHostPass(_Arriving):
    """A Phone arriving at the session with its Host pass, to be let in as the Host's Phone."""

    host_pass: str


@dataclass(frozen=True)
class ArrivalWithInvite(_Arriving):
    """A Phone arriving at the session with the session's invite, to be let in as a Guest's Phone."""

    invite: str


# What a Phone arrives at the session with: its Host pass or the session's invite.
type Arrival = ArrivalWithHostPass | ArrivalWithInvite


def read_arrival(query: Mapping[str, str]) -> Arrival:
    """What a Phone arrived with, from the query of the path it opened its text connection at."""
    for arrival in typing.get_args(Arrival.__value__):
        names = [field.name for field in dataclasses.fields(arrival)]
        if all(name in query for name in names):
            return typing.cast(Arrival, arrival(**{name: query[name] for name in names}))
    # A Phone that arrives with neither arrives with an empty Host pass, which lets no Phone in.
    return ArrivalWithHostPass("")
