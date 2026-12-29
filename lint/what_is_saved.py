from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass


@dataclass(frozen=True)
class NeverChanges:
    pass


@dataclass(frozen=True)
class OnlyAddedTo:
    kinds: tuple[str, ...]
    for_people: Mapping[str, Sequence[str]]


@dataclass(frozen=True)
class MayChange:
    columns: Mapping[str, tuple[str, ...]]
    for_people: Mapping[str, Sequence[str]]


@dataclass(frozen=True)
class HoldsAState:
    column: str
    home: str
    also_asked: Mapping[str, str]


@dataclass(frozen=True)
class IsAState:
    home: str


@dataclass(frozen=True)
class Saved:
    columns: str
    row_is: str
    moves: NeverChanges | OnlyAddedTo | MayChange | HoldsAState | IsAState
    added_in: tuple[str, ...]
    taken_out: Mapping[str, str]


SAVED: Mapping[str, Saved] = {
    "accounts": Saved(
        "id INTEGER PRIMARY KEY AUTOINCREMENT, google_id TEXT NOT NULL UNIQUE, name TEXT NOT NULL, email TEXT NOT NULL",
        "a person who has signed in, called what Google called them the last time. The row goes when they delete their Account",
        MayChange({"name": ("person.name",), "email": ("person.email",)}, for_people={}),
        added_in=("Accounts.sign_in",),
        taken_out={"Accounts.delete": "DELETE FROM accounts WHERE id = ?"},
    ),
    "hashed_sign_ins": Saved(
        "mark_hash TEXT PRIMARY KEY, account INTEGER NOT NULL REFERENCES accounts ON DELETE CASCADE, last_used TEXT NOT NULL",
        "one browser that is signed in, and when it last was here. The row goes when it signs out or stays away too long",
        MayChange({"last_used": ("self._clock.now().isoformat()", "now.isoformat()")}, for_people={}),
        added_in=("Accounts.sign_in",),
        taken_out={"Accounts._end_sign_ins": "DELETE FROM hashed_sign_ins WHERE mark_hash = ? OR last_used < ?"},
    ),
    "groups": Saved(
        "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL",
        "a Group, for as long as it has a member",
        NeverChanges(),
        added_in=("Groups.make",),
        taken_out={"Groups._let_go": "DELETE FROM groups WHERE id NOT IN (SELECT group_id FROM members)"},
    ),
    "members": Saved(
        "group_id INTEGER NOT NULL REFERENCES groups ON DELETE CASCADE, account INTEGER NOT NULL, PRIMARY KEY (group_id, account)",
        "that an Account is in a Group. There is no other way to stand to one: whoever leaves has no row",
        NeverChanges(),
        added_in=("Groups.make", "Groups.join"),
        taken_out={"Groups._let_go": "DELETE FROM members WHERE group_id = ? AND account = ?"},
    ),
    "voices": Saved(
        "group_id INTEGER NOT NULL REFERENCES groups ON DELETE CASCADE, id TEXT NOT NULL, version INTEGER NOT NULL, "
        "voice TEXT NOT NULL, PRIMARY KEY (group_id, id)",
        "a voice as a Group last heard it. what_stands of shared/desk_link/voices.py alone says which change stands",
        MayChange({"version": ("now.version",), "voice": ("written(now.voice)",)}, for_people={}),
        added_in=("Groups.change_voice",),
        taken_out={"Groups.change_voice": "DELETE FROM voices WHERE group_id = ? AND id = ?"},
    ),
    "forgotten_voices": Saved(
        "group_id INTEGER NOT NULL REFERENCES groups ON DELETE CASCADE, id TEXT NOT NULL, PRIMARY KEY (group_id, id)",
        "a voice that what_stands says is forgotten. Its own row must go, name and voiceprint with it, and this keeps a "
        "session that still remembers it from bringing it back",
        NeverChanges(),
        added_in=("Groups.change_voice",),
        taken_out={},
    ),
    "own_voices": Saved(
        "group_id INTEGER NOT NULL, id TEXT NOT NULL, account INTEGER NOT NULL, PRIMARY KEY (group_id, id), "
        "FOREIGN KEY (group_id, id) REFERENCES voices ON DELETE CASCADE",
        "whose voice it is, once a person has said that it is theirs. Nobody else's saying so changes it",
        NeverChanges(),
        added_in=("Groups.claim_voice",),
        taken_out={"Groups.disclaim_voice": "DELETE FROM own_voices WHERE account = ? AND group_id = ? AND id = ?"},
    ),
    "payments": Saved(
        "id TEXT PRIMARY KEY, account INTEGER NOT NULL, paid_cents INTEGER NOT NULL, fee_cents INTEGER NOT NULL, "
        "cut_cents INTEGER NOT NULL",
        "a payment that Stripe took. It is only ever added to, as an account book is",
        NeverChanges(),
        added_in=("Ledger.add_purchase",),
        taken_out={},
    ),
    "ledger": Saved(
        "id INTEGER PRIMARY KEY, account INTEGER NOT NULL, at TEXT NOT NULL, kind TEXT NOT NULL, cents INTEGER NOT NULL, "
        "gift_cents INTEGER NOT NULL, session INTEGER, payment TEXT REFERENCES payments, note TEXT",
        "a sum that came or went, and why. It is only ever added to, and what an Account holds is the sum of its lines",
        OnlyAddedTo(("gift", "gift_taken_back", "bought", "session", "refunded"), for_people={"note": ()}),
        added_in=("Ledger._add",),
        taken_out={},
    ),
    "refunds_taken": Saved(
        "key TEXT PRIMARY KEY, account INTEGER NOT NULL, payment TEXT NOT NULL REFERENCES payments, cents INTEGER NOT NULL, "
        "taken_at TEXT NOT NULL",
        "money taken from an Account that Stripe hasn't said it gave back. The row goes when Stripe says so, and never before",
        IsAState("voicewell.front_desk.credits.refund_life"),
        added_in=("Ledger.take_to_refund",),
        taken_out={"Ledger.refund_made": "DELETE FROM refunds_taken WHERE key = ?"},
    ),
    "tabs": Saved(
        "session INTEGER PRIMARY KEY, host INTEGER NOT NULL, kept TEXT NOT NULL",
        "what one session costs its Host: a Tab while it runs, and its Receipt from then on",
        HoldsAState("kept", "voicewell.front_desk.credits.tab_life", {}),
        added_in=("Tabs.open",),
        taken_out={"Tabs._happens": "DELETE FROM tabs WHERE session = ?"},
    ),
    "closed_accounts": Saved(
        "account INTEGER PRIMARY KEY",
        "a deleted Account. Its own row goes, name and email with it, so only its number is left to say that money paid for "
        "it late goes back",
        NeverChanges(),
        added_in=("Credits.close",),
        taken_out={},
    ),
    "sessions": Saved(
        "number INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, secret TEXT NOT NULL UNIQUE, host_key TEXT NOT NULL UNIQUE, "
        "guest_key TEXT NOT NULL UNIQUE, host INTEGER NOT NULL, group_id INTEGER NOT NULL, group_name TEXT NOT NULL, "
        "started_at TEXT NOT NULL, stage TEXT NOT NULL",
        "a session: who started it for whom and with which keys, none of which change, and its Stage, which says all the rest",
        HoldsAState(
            "stage",
            "voicewell.front_desk.sessions.life",
            {"KeptSessions.usual_start_seconds": "stage ->> '$.cost.ready_at' AS ready_at"},
        ),
        added_in=("KeptSessions.add",),
        taken_out={},
    ),
    "start_logs": Saved(
        "session INTEGER PRIMARY KEY, log TEXT NOT NULL",
        "what a GPU printed, for the owner to read after a start that failed. Nothing but a person reads it",
        MayChange({"session": ("session",), "log": ("log[-_LONGEST:]",)}, for_people={"log": ("StartLogs.of",)}),
        added_in=("StartLogs.keep",),
        taken_out={"StartLogs.forget": "DELETE FROM start_logs WHERE session = ?"},
    ),
    "session_cap": Saved(
        "cap INTEGER NOT NULL",
        "the one number of sessions the owner allows at once",
        NeverChanges(),
        added_in=("Sessions.allow_at_most",),
        taken_out={"Sessions.allow_at_most": "DELETE FROM session_cap"},
    ),
}


def homes_saved(tables: Mapping[str, Saved]) -> AbstractSet[str]:
    return {each.moves.home for each in tables.values() if isinstance(each.moves, HoldsAState | IsAState)}
