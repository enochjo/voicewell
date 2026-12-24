"""Groups: who meets together, and the Enrolled voices kept for them."""

from dataclasses import dataclass
from typing import NewType

from voicewell.front_desk.database import AccountId, Database
from voicewell.shared.desk_link import EnrolledVoice, KeepVoice, KeptVoice, VoiceChange, VoiceForgotten
from voicewell.shared.wire import read_any_version, written

__all__ = ["Group", "GroupId", "Groups"]

# A Group's own number, never another's, even once it is gone.
GroupId = NewType("GroupId", int)


@dataclass(frozen=True)
class Group:
    """One Group, as its Members see it."""

    id: GroupId
    name: str


class Groups:
    """The Groups kept in `database`. One goes with its last Member, and all its Enrolled voices with it."""

    def __init__(self, database: Database) -> None:
        self._database = database
        with database.changing() as tables:
            # AUTOINCREMENT gives no number twice, even once its Group is gone.
            tables.execute(
                "CREATE TABLE IF NOT EXISTS groups (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL)"
            )
            tables.execute(
                "CREATE TABLE IF NOT EXISTS members (group_id INTEGER NOT NULL REFERENCES groups ON DELETE CASCADE, "
                "account INTEGER NOT NULL, PRIMARY KEY (group_id, account))"
            )
            # `voice` is an EnrolledVoice.
            tables.execute(
                "CREATE TABLE IF NOT EXISTS voices (group_id INTEGER NOT NULL REFERENCES groups ON DELETE CASCADE, "
                "id TEXT NOT NULL, version INTEGER NOT NULL, voice TEXT NOT NULL, PRIMARY KEY (group_id, id))"
            )

    def of(self, account: AccountId) -> tuple[Group, ...]:
        """Every Group `account` is a Member of, in the order they were made."""
        return self._where("id IN (SELECT group_id FROM members WHERE account = ?)", account)

    def every(self) -> tuple[Group, ...]:
        """Every Group there is, in the order they were made."""
        return self._where("TRUE")

    def make(self, account: AccountId, name: str) -> Group:
        """A new Group named `name`, as typed, with `account` its only Member."""
        with self._database.changing() as tables:
            ((made,),) = tables.execute("INSERT INTO groups (name) VALUES (?) RETURNING id", (name.strip(),)).fetchall()
            tables.execute("INSERT INTO members VALUES (?, ?)", (made, account))
        return Group(made, name.strip())

    def join(self, account: AccountId, group: GroupId) -> Group | None:
        """Makes `account` a Member of `group`, if it isn't one yet. None when the Group is gone."""
        with self._database.changing() as tables:
            joined = next(iter(self._where("id = ?", group)), None)
            if joined is not None:
                tables.execute("INSERT INTO members VALUES (?, ?) ON CONFLICT DO NOTHING", (group, account))
        return joined

    def leave(self, account: AccountId) -> None:
        """Takes `account` out of every Group it is a Member of."""
        with self._database.changing() as tables:
            tables.execute("DELETE FROM members WHERE account = ?", (account,))
            tables.execute("DELETE FROM groups WHERE id NOT IN (SELECT group_id FROM members)")

    def voices(self, group: GroupId) -> tuple[KeptVoice, ...]:
        """Every Enrolled voice of `group`, none once it is gone."""
        return self._voices("group_id = ?", group)

    def change_voice(self, group: GroupId, change: VoiceChange) -> KeptVoice | VoiceForgotten:
        """Makes `change`, unless the voice is no longer at the version it names, and answers how the voice is kept now. One
        already made is answered so again. Forgetting with no version forgets it whatever its version is."""
        with self._database.changing() as tables:
            if not self._where("id = ?", group):
                return VoiceForgotten()
            voice_id = change.voice.id if isinstance(change, KeepVoice) else change.voice_id
            kept = next(iter(self._voices("group_id = ? AND id = ?", group, voice_id)), None)
            if isinstance(change, KeepVoice):
                if kept is not None and kept.voice == change.voice:
                    return kept
                if change.version != (None if kept is None else kept.version):
                    return kept or VoiceForgotten()
                now = KeptVoice(change.voice, (change.version or 0) + 1)
                tables.execute(
                    "INSERT OR REPLACE INTO voices VALUES (?, ?, ?, ?)",
                    (group, voice_id, now.version, written(now.voice)),
                )
                return now
            if kept is not None and change.version not in (None, kept.version):
                return kept
            tables.execute("DELETE FROM voices WHERE group_id = ? AND id = ?", (group, voice_id))
            return VoiceForgotten()

    def _voices(self, condition: str, *values: int | str) -> tuple[KeptVoice, ...]:
        rows = self._database.read(f"SELECT voice, version FROM voices WHERE {condition} ORDER BY id", *values)
        return tuple(KeptVoice(read_any_version(voice, EnrolledVoice), version) for voice, version in rows)

    def _where(self, condition: str, *values: int) -> tuple[Group, ...]:
        rows = self._database.read(f"SELECT id, name FROM groups WHERE {condition} ORDER BY id", *values)
        return tuple(Group(*row) for row in rows)
