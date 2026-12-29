from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, NewType

from voicewell.front_desk.database import AccountId, Database
from voicewell.shared.desk_link import (
    EnrolledVoice,
    ForgetVoice,
    KeptVoice,
    VoiceChange,
    VoiceForgotten,
    VoiceId,
    voice_saved,
    what_stands,
)
from voicewell.shared.names import MadeName
from voicewell.shared.wire import read_any_version, read_rows, written

__all__ = ["Group", "GroupId", "Groups", "MayJoin", "VoiceInGroup"]

GroupId = NewType("GroupId", int)


@dataclass(frozen=True)
class Group:
    id: GroupId
    name: MadeName


@dataclass(frozen=True)
class MayJoin:
    group: GroupId


type Whose = Literal["yours", "someones", "nobodys"]


@dataclass(frozen=True)
class VoiceInGroup:
    group: GroupId
    id: VoiceId
    name: MadeName
    whose: Whose


@dataclass(frozen=True)
class _Member:
    account: AccountId


@dataclass(frozen=True)
class _OwnVoice:
    group_id: GroupId
    id: VoiceId


@dataclass(frozen=True)
class _SavedVoice:
    voice: str
    version: int


@dataclass(frozen=True)
class _KnownVoice:
    group_id: GroupId
    voice: str
    account: AccountId | None


class Groups:
    def __init__(self, database: Database) -> None:
        self._database = database
        with database.changing() as tables:
            tables.execute(
                "CREATE TABLE IF NOT EXISTS groups (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL)"
            )
            tables.execute(
                "CREATE TABLE IF NOT EXISTS members (group_id INTEGER NOT NULL REFERENCES groups ON DELETE CASCADE, "
                "account INTEGER NOT NULL, PRIMARY KEY (group_id, account))"
            )
            tables.execute(
                "CREATE TABLE IF NOT EXISTS voices (group_id INTEGER NOT NULL REFERENCES groups ON DELETE CASCADE, "
                "id TEXT NOT NULL, version INTEGER NOT NULL, voice TEXT NOT NULL, PRIMARY KEY (group_id, id))"
            )
            tables.execute(
                "CREATE TABLE IF NOT EXISTS own_voices (group_id INTEGER NOT NULL, id TEXT NOT NULL, "
                "account INTEGER NOT NULL, PRIMARY KEY (group_id, id), "
                "FOREIGN KEY (group_id, id) REFERENCES voices ON DELETE CASCADE)"
            )
            tables.execute(
                "CREATE TABLE IF NOT EXISTS forgotten_voices (group_id INTEGER NOT NULL REFERENCES groups "
                "ON DELETE CASCADE, id TEXT NOT NULL, PRIMARY KEY (group_id, id))"
            )

    def of(self, account: AccountId) -> tuple[Group, ...]:
        return tuple(
            self._database.read(
                Group,
                "SELECT id, name FROM groups WHERE id IN (SELECT group_id FROM members WHERE account = ?) ORDER BY id",
                account,
            )
        )

    def every(self) -> tuple[Group, ...]:
        return tuple(self._database.read(Group, "SELECT id, name FROM groups ORDER BY id"))

    def make(self, account: AccountId, name: str) -> Group:
        with self._database.changing() as tables:
            added = tables.execute("INSERT INTO groups (name) VALUES (?) RETURNING id, name", (MadeName(name.strip()),))
            (made,) = read_rows(added, Group)
            tables.execute("INSERT INTO members VALUES (?, ?)", (made.id, account))
        return made

    def join(self, account: AccountId, may: MayJoin) -> Group | None:
        with self._database.changing() as tables:
            joined = self._numbered(may.group)
            if joined is not None:
                tables.execute("INSERT INTO members VALUES (?, ?) ON CONFLICT DO NOTHING", (joined.id, account))
        return joined

    def members(self, group: GroupId) -> tuple[AccountId, ...]:
        rows = self._database.read(_Member, "SELECT account FROM members WHERE group_id = ? ORDER BY account", group)
        return tuple(row.account for row in rows)

    def remove(self, group: GroupId, member: AccountId, *, by: AccountId, group_may_go: bool) -> None:
        with self._database.changing():
            members = self.members(group)
            if by in members and (group_may_go or members != (member,)):
                self._let_go(group, member)

    def _let_go(self, group: GroupId, member: AccountId) -> None:
        with self._database.changing() as tables:
            tables.execute("DELETE FROM members WHERE group_id = ? AND account = ?", (group, member))
            tables.execute("DELETE FROM groups WHERE id NOT IN (SELECT group_id FROM members)")

    def leave(self, account: AccountId) -> None:
        with self._database.changing():
            for own in self._database.read(_OwnVoice, "SELECT group_id, id FROM own_voices WHERE account = ?", account):
                self.change_voice(own.group_id, ForgetVoice(own.id, version=None))
            for group in self.of(account):
                self._let_go(group.id, account)

    def voices(self, group: GroupId) -> tuple[KeptVoice, ...]:
        rows = self._database.read(
            _SavedVoice, "SELECT voice, version FROM voices WHERE group_id = ? ORDER BY id", group
        )
        return _as_kept_voices(rows)

    def voices_known_to(self, account: AccountId) -> tuple[VoiceInGroup, ...]:
        rows = self._database.read(
            _KnownVoice,
            "SELECT group_id, voice, account FROM voices LEFT JOIN own_voices USING (group_id, id) "
            "WHERE group_id IN (SELECT group_id FROM members WHERE account = ?) "
            "ORDER BY group_id, voice ->> 'name' COLLATE NOCASE, id",
            account,
        )
        known = []
        for row in rows:
            voice = read_any_version(row.voice, EnrolledVoice)
            whose: Whose = "nobodys" if row.account is None else "yours" if row.account == account else "someones"
            known.append(VoiceInGroup(row.group_id, voice.id, MadeName(voice.name), whose))
        return tuple(known)

    def claim_voice(self, group: GroupId, voice_id: VoiceId, *, by: AccountId) -> None:
        with self._database.changing() as tables:
            if by in self.members(group):
                tables.execute(
                    "INSERT INTO own_voices SELECT group_id, id, ? FROM voices WHERE group_id = ? AND id = ? "
                    "ON CONFLICT DO NOTHING",
                    (by, group, voice_id),
                )

    def disclaim_voice(self, group: GroupId, voice_id: VoiceId, *, by: AccountId) -> None:
        with self._database.changing() as tables:
            if by in self.members(group):
                tables.execute(
                    "DELETE FROM own_voices WHERE account = ? AND group_id = ? AND id = ?", (by, group, voice_id)
                )

    def delete_voice(self, group: GroupId, voice_id: VoiceId, *, by: AccountId) -> None:
        with self._database.changing():
            if by in self.members(group):
                self.change_voice(group, ForgetVoice(voice_id, version=None))

    def change_voice(self, group: GroupId, change: VoiceChange) -> KeptVoice | VoiceForgotten:
        with self._database.changing() as tables:
            kept = self._kept(group, change.voice_id)
            was_forgotten = self._numbered(group) is None or self._was_forgotten(group, change.voice_id)
            now = what_stands(kept, change, was_forgotten=was_forgotten)
            if isinstance(now, KeptVoice):
                tables.execute(
                    "INSERT INTO voices VALUES (?, ?, ?, ?) ON CONFLICT DO UPDATE SET version = excluded.version, "
                    "voice = excluded.voice",
                    (group, change.voice_id, now.version, written(now.voice)),
                )
            else:
                tables.execute(
                    "INSERT INTO forgotten_voices SELECT id, ? FROM groups WHERE id = ? ON CONFLICT DO NOTHING",
                    (change.voice_id, group),
                )
                tables.execute("DELETE FROM voices WHERE group_id = ? AND id = ?", (group, change.voice_id))
            return now

    def _kept(self, group: GroupId, voice_id: VoiceId) -> KeptVoice | None:
        rows = self._database.read(
            _SavedVoice, "SELECT voice, version FROM voices WHERE group_id = ? AND id = ?", group, voice_id
        )
        return next(iter(_as_kept_voices(rows)), None)

    def _was_forgotten(self, group: GroupId, voice_id: VoiceId) -> bool:
        return bool(
            self._database.read(
                _OwnVoice, "SELECT group_id, id FROM forgotten_voices WHERE group_id = ? AND id = ?", group, voice_id
            )
        )

    def _numbered(self, group: GroupId) -> Group | None:
        return next(iter(self._database.read(Group, "SELECT id, name FROM groups WHERE id = ?", group)), None)


def _as_kept_voices(rows: Sequence[_SavedVoice]) -> tuple[KeptVoice, ...]:
    return tuple(voice_saved(row.voice, row.version) for row in rows)
