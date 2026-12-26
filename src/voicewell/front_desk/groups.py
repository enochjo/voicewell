from dataclasses import dataclass
from typing import Literal, NewType

from voicewell.front_desk.database import AccountId, Database
from voicewell.shared.desk_link import (
    EnrolledVoice,
    ForgetVoice,
    KeepVoice,
    KeptVoice,
    VoiceChange,
    VoiceForgotten,
    VoiceId,
)
from voicewell.shared.wire import read_any_version, written

__all__ = ["Group", "GroupId", "Groups", "VoiceInGroup"]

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
        return self._where("id IN (SELECT group_id FROM members WHERE account = ?)", account)

    def every(self) -> tuple[Group, ...]:
        return self._where("TRUE")

    def make(self, account: AccountId, name: str) -> Group:
        with self._database.changing() as tables:
            named = "INSERT INTO groups (name) VALUES (?) RETURNING id, name"
            made = Group(*tables.execute(named, (name.strip(),)).fetchone())
            tables.execute("INSERT INTO members VALUES (?, ?)", (made.id, account))
        return made

    def join(self, account: AccountId, group: GroupId) -> Group | None:
        with self._database.changing() as tables:
            joined = next(iter(self._where("id = ?", group)), None)
            if joined is not None:
                tables.execute("INSERT INTO members VALUES (?, ?) ON CONFLICT DO NOTHING", (group, account))
        return joined

    def members(self, group: GroupId) -> tuple[AccountId, ...]:
        rows = self._database.read("SELECT account FROM members WHERE group_id = ? ORDER BY account", group)
        return tuple(row["account"] for row in rows)

    def remove(self, group: GroupId, member: AccountId, *, by: AccountId, group_may_go: bool) -> None:
        with self._database.changing() as tables:
            members = self.members(group)
            if by in members and (group_may_go or members != (member,)):
                tables.execute("DELETE FROM members WHERE group_id = ? AND account = ?", (group, member))
                tables.execute("DELETE FROM groups WHERE id NOT IN (SELECT group_id FROM members)")

    def leave(self, account: AccountId) -> None:
        with self._database.changing():
            self._forget("(group_id, id) IN (SELECT group_id, id FROM own_voices WHERE account = ?)", account)
            for group in self.of(account):
                self.remove(group.id, account, by=account, group_may_go=True)

    def voices(self, group: GroupId) -> tuple[KeptVoice, ...]:
        return self._voices("group_id = ?", group)

    def voices_known_to(self, account: AccountId) -> tuple[VoiceInGroup, ...]:
        rows = self._database.read(
            "SELECT group_id, voice, account FROM voices LEFT JOIN own_voices USING (group_id, id) "
            "WHERE group_id IN (SELECT group_id FROM members WHERE account = ?) "
            "ORDER BY group_id, voice ->> 'name' COLLATE NOCASE, id",
            account,
        )
        known = []
        for group, kept, owner in rows:
            voice = read_any_version(kept, EnrolledVoice)
            whose: Whose = "nobodys" if owner is None else "yours" if owner == account else "someones"
            known.append(VoiceInGroup(group, voice.id, voice.name, whose))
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
            if not self._where("id = ?", group):
                return VoiceForgotten()
            voice_id = change.voice.id if isinstance(change, KeepVoice) else change.voice_id
            kept = next(iter(self._voices("group_id = ? AND id = ?", group, voice_id)), None)
            if isinstance(change, KeepVoice):
                if kept is not None and kept.voice == change.voice:
                    return kept
                if change.version != (None if kept is None else kept.version) or self._forgotten(group, voice_id):
                    return kept or VoiceForgotten()
                now = KeptVoice(change.voice, (change.version or 0) + 1)
                tables.execute(
                    "INSERT INTO voices VALUES (?, ?, ?, ?) ON CONFLICT DO UPDATE SET version = excluded.version, "
                    "voice = excluded.voice",
                    (group, voice_id, now.version, written(now.voice)),
                )
                return now
            if kept is not None and change.version not in (None, kept.version):
                return kept
            self._forget("group_id = ? AND id = ?", group, voice_id)
            return VoiceForgotten()

    def _forget(self, condition: str, *values: int | str) -> None:
        with self._database.changing() as tables:
            tables.execute(f"INSERT INTO forgotten_voices SELECT group_id, id FROM voices WHERE {condition}", values)
            tables.execute(f"DELETE FROM voices WHERE {condition}", values)

    def _forgotten(self, group: GroupId, voice_id: VoiceId) -> bool:
        return bool(
            self._database.read("SELECT 1 FROM forgotten_voices WHERE group_id = ? AND id = ?", group, voice_id)
        )

    def _voices(self, condition: str, *values: int | str) -> tuple[KeptVoice, ...]:
        rows = self._database.read(f"SELECT voice, version FROM voices WHERE {condition} ORDER BY id", *values)
        return tuple(KeptVoice(read_any_version(voice, EnrolledVoice), version) for voice, version in rows)

    def _where(self, condition: str, *values: int) -> tuple[Group, ...]:
        rows = self._database.read(f"SELECT id, name FROM groups WHERE {condition} ORDER BY id", *values)
        return tuple(Group(*row) for row in rows)
