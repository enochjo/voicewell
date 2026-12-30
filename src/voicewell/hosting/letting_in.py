import secrets
from base64 import b64decode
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

__all__ = ["let_in", "make_keys", "start_for"]


def start_for(
    asked: StartSession, groups: Groups, start: Callable[[Group], YourSession | AllRoomsBusy], *, host: AccountId
) -> YourSession | AllRoomsBusy | NotAMember | None:
    if not _is_a_key(asked.host_key):
        return None
    group = next((group for group in groups.of(host) if group.id == asked.group), None)
    return NotAMember() if group is None else start(group)


def make_keys(host_key: HostKey) -> SessionKeys:
    return SessionKeys(host_key, GuestKey(secrets.token_urlsafe(24)))


def let_in(key: SessionKey, keys: SessionKeys, group: Group, *, sound_goes: str, costs_credits: bool) -> YourSession:
    if key == keys.host_key:
        return Hosting(keys.host_key, keys.guest_key, group.name, sound_goes, costs_credits)
    return Visiting(keys.guest_key, group.name, sound_goes)


def _is_a_key(key: str) -> bool:
    try:
        return len(b64decode(key, validate=True)) == KEY_BYTES
    except ValueError:
        return False
