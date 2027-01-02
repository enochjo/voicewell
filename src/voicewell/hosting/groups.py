import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, NewType

from voicewell.hosting.database import Database
from voicewell.shared.desk_link import (
    ChangeMark,
    EnrolledVoice,
    KeptVoice,
    VoiceChange,
    VoiceForgotten,
    VoiceId,
    what_stands,
)
from voicewell.shared.wire import read_any_version, written

__all__ = ["AccountId", "ForgetWhateverIsKept", "Group", "GroupId", "Groups", "VoiceInGroup"]

log = logging.getLogger(__name__)

AccountId = NewType("AccountId", int)
GroupId = NewType("GroupId", int)


@dataclass(frozen=True)
class Group:
    id: GroupId
    name: str


type Whose = Literal["yours", "someones", "nobodys"]


@dataclass(frozen=True)
class VoiceInGroup:
    group: GroupId
    id: VoiceId
    name: str
    whose: Whose


@dataclass(frozen=True)
class ForgetWhateverIsKept:
    voice_id: VoiceId


@dataclass(frozen=True)
class _VoiceRow:
    voice: str
    mark: ChangeMark


@dataclass(frozen=True)
class _KnownVoiceRow:
    group_id: GroupId
    voice: str
    account: AccountId | None


class Groups:
    def __init__(self, database: Database) -> None:
        self._database = database
        with database.changing() as tables:
            self._erase_voices_kept_before_changes_had_marks()
            tables.execute(
                "CREATE TABLE IF NOT EXISTS groups (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL)"
            )
            tables.execute(
                "CREATE TABLE IF NOT EXISTS members (group_id INTEGER NOT NULL REFERENCES groups ON DELETE CASCADE, "
                "account INTEGER NOT NULL, PRIMARY KEY (group_id, account))"
            )
            tables.execute(
                "CREATE TABLE IF NOT EXISTS voices (group_id INTEGER NOT NULL REFERENCES groups ON DELETE CASCADE, "
                "id TEXT NOT NULL, mark TEXT NOT NULL, voice TEXT NOT NULL, PRIMARY KEY (group_id, id))"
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

    def _erase_voices_kept_before_changes_had_marks(self) -> None:
        with self._database.changing() as tables:
            older = "SELECT 1 FROM sqlite_master WHERE name = 'voices' AND sql LIKE '%version INTEGER%'"
            if not self._database.read(older, int):
                return
            tables.execute("DROP TABLE voices")
        log.warning("Every Enrolled voice saved by an older Voicewell is erased")

    def of(self, account: AccountId) -> tuple[Group, ...]:
        return tuple(
            self._database.read(
                "SELECT id, name FROM groups WHERE id IN (SELECT group_id FROM members WHERE account = ?) ORDER BY id",
                Group,
                account,
            )
        )

    def every(self) -> tuple[Group, ...]:
        return tuple(self._database.read("SELECT id, name FROM groups ORDER BY id", Group))

    def make(self, account: AccountId, name: str) -> Group:
        with self._database.changing() as tables:
            named = "INSERT INTO groups (name) VALUES (?) RETURNING id, name"
            made = tables.added(named, Group, name.strip())
            tables.execute("INSERT INTO members VALUES (?, ?)", made.id, account)
        return made

    def join(self, account: AccountId, group: GroupId) -> Group | None:
        with self._database.changing() as tables:
            joined = self._numbered(group)
            if joined is not None:
                tables.execute("INSERT INTO members VALUES (?, ?) ON CONFLICT DO NOTHING", group, account)
        return joined

    def members(self, group: GroupId) -> tuple[AccountId, ...]:
        members = "SELECT account FROM members WHERE group_id = ? ORDER BY account"
        return tuple(self._database.read(members, AccountId, group))

    def remove(self, group: GroupId, member: AccountId, *, by: AccountId, group_may_go: bool) -> None:
        with self._database.changing() as tables:
            members = self.members(group)
            if by in members and (group_may_go or members != (member,)):
                tables.execute("DELETE FROM members WHERE group_id = ? AND account = ?", group, member)
                tables.execute("DELETE FROM groups WHERE id NOT IN (SELECT group_id FROM members)")

    def leave(self, account: AccountId) -> None:
        with self._database.changing() as tables:
            tables.execute(
                "INSERT INTO forgotten_voices SELECT group_id, id FROM voices "
                "WHERE (group_id, id) IN (SELECT group_id, id FROM own_voices WHERE account = ?)",
                account,
            )
            tables.execute(
                "DELETE FROM voices WHERE (group_id, id) IN (SELECT group_id, id FROM own_voices WHERE account = ?)",
                account,
            )
            for group in self.of(account):
                self.remove(group.id, account, by=account, group_may_go=True)

    def voices(self, group: GroupId) -> tuple[KeptVoice, ...]:
        return _as_kept_voices(
            self._database.read("SELECT voice, mark FROM voices WHERE group_id = ? ORDER BY id", _VoiceRow, group)
        )

    def voices_known_to(self, account: AccountId) -> tuple[VoiceInGroup, ...]:
        rows = self._database.read(
            "SELECT group_id, voice, account FROM voices LEFT JOIN own_voices USING (group_id, id) "
            "WHERE group_id IN (SELECT group_id FROM members WHERE account = ?) "
            "ORDER BY group_id, voice ->> 'name' COLLATE NOCASE, id",
            _KnownVoiceRow,
            account,
        )
        known = []
        for row in rows:
            voice = read_any_version(row.voice, EnrolledVoice)
            whose: Whose = "nobodys" if row.account is None else "yours" if row.account == account else "someones"
            known.append(VoiceInGroup(row.group_id, voice.id, voice.name, whose))
        return tuple(known)

    def claim_voice(self, group: GroupId, voice_id: VoiceId, *, by: AccountId) -> None:
        with self._database.changing() as tables:
            if by in self.members(group):
                tables.execute(
                    "INSERT INTO own_voices SELECT group_id, id, ? FROM voices WHERE group_id = ? AND id = ? "
                    "ON CONFLICT DO NOTHING",
                    by,
                    group,
                    voice_id,
                )

    def disclaim_voice(self, group: GroupId, voice_id: VoiceId, *, by: AccountId) -> None:
        with self._database.changing() as tables:
            if by in self.members(group):
                tables.execute(
                    "DELETE FROM own_voices WHERE account = ? AND group_id = ? AND id = ?", by, group, voice_id
                )

    def delete_voice(self, group: GroupId, voice_id: VoiceId, *, by: AccountId) -> None:
        with self._database.changing():
            if by in self.members(group):
                self.change_voice(group, ForgetWhateverIsKept(voice_id))

    def change_voice(self, group: GroupId, change: VoiceChange | ForgetWhateverIsKept) -> KeptVoice | VoiceForgotten:
        with self._database.changing() as tables:
            if self._numbered(group) is None:
                return VoiceForgotten()
            kept = self._kept(group, change.voice_id)
            now = VoiceForgotten() if isinstance(change, ForgetWhateverIsKept) else what_stands(kept, change)
            if now == kept:
                return now
            if isinstance(now, KeptVoice):
                tables.execute(
                    "INSERT INTO voices VALUES (?, ?, ?, ?) ON CONFLICT DO UPDATE SET mark = excluded.mark, "
                    "voice = excluded.voice",
                    group,
                    change.voice_id,
                    now.mark,
                    written(now.voice),
                )
            else:
                tables.execute("INSERT INTO forgotten_voices VALUES (?, ?)", group, change.voice_id)
                tables.execute("DELETE FROM voices WHERE group_id = ? AND id = ?", group, change.voice_id)
            return now

    def _kept(self, group: GroupId, voice_id: VoiceId) -> KeptVoice | VoiceForgotten | None:
        rows = self._database.read(
            "SELECT voice, mark FROM voices WHERE group_id = ? AND id = ?", _VoiceRow, group, voice_id
        )
        forgotten = "SELECT 1 FROM forgotten_voices WHERE group_id = ? AND id = ?"
        if not rows:
            return VoiceForgotten() if self._database.read(forgotten, int, group, voice_id) else None
        (kept,) = _as_kept_voices(rows)
        return kept

    def _numbered(self, group: GroupId) -> Group | None:
        return next(iter(self._database.read("SELECT id, name FROM groups WHERE id = ?", Group, group)), None)


def _as_kept_voices(rows: Sequence[_VoiceRow]) -> tuple[KeptVoice, ...]:
    return tuple(KeptVoice(read_any_version(row.voice, EnrolledVoice), row.mark) for row in rows)
