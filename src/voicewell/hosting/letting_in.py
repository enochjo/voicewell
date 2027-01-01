import secrets
from base64 import b64decode
from collections import deque
from collections.abc import Callable

from voicewell.hosting.groups import AccountId, Group, Groups
from voicewell.hosting.page_asks import (
    KEY_BYTES,
    AllRoomsBusy,
    Hosting,
    NotAMember,
    StartSession,
    Visiting,
    YourSession,
)
from voicewell.shared.desk_link import GuestKey, HostKey, SessionKey, SessionKeys

__all__ = ["SpentKeys", "let_in", "make_keys", "start_for"]

_SPENT_KEPT = 10_000


class SpentKeys:
    def __init__(self) -> None:
        self._keys: deque[HostKey] = deque(maxlen=_SPENT_KEPT)

    def add(self, host_key: HostKey) -> None:
        if _is_a_key(host_key):
            self._keys.append(host_key)

    def let_in_to_the_ended(self, host_key: HostKey, group: Group, *, costs_credits: bool) -> YourSession | None:
        if host_key not in self._keys:
            return None
        return let_in(host_key, make_keys(host_key), group, costs_credits=costs_credits)


def start_for(
    asked: StartSession, groups: Groups, start: Callable[[Group], YourSession | AllRoomsBusy], *, host: AccountId
) -> YourSession | AllRoomsBusy | NotAMember | None:
    if not _is_a_key(asked.host_key):
        return None
    group = next((group for group in groups.of(host) if group.id == asked.group), None)
    return NotAMember() if group is None else start(group)


def make_keys(host_key: HostKey) -> SessionKeys:
    return SessionKeys(host_key, GuestKey(secrets.token_urlsafe(24)))


def let_in(key: SessionKey, keys: SessionKeys, group: Group, *, costs_credits: bool) -> YourSession:
    if key == keys.host_key:
        return Hosting(keys.host_key, keys.guest_key, group.name, costs_credits)
    return Visiting(keys.guest_key, group.name)


def _is_a_key(key: str) -> bool:
    try:
        return len(b64decode(key, validate=True)) == KEY_BYTES
    except ValueError:
        return False
