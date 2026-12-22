"""Accounts and Groups: each Account, made the first time someone signs in at the Front desk with Google, each
Phone's sign-in, which lasts across reloads, restarts and deploys until the Phone signs out, and each Group with its
Members."""

import asyncio
import secrets
import sqlite3
from dataclasses import dataclass

from voicewell.accounts.google_sign_in import GoogleSignIn
from voicewell.credits import Credits, dollars
from voicewell.front_desk_database import FrontDeskDatabase
from voicewell.home_shelf import HomeShelf
from voicewell.phone_link import (
    BecameAMember,
    BecomeAMemberAnswer,
    CheckoutOpened,
    GroupMade,
    Groups,
    MembershipRefused,
    SignedIn,
    SignedOut,
    SignInState,
)
from voicewell.voice_files import on_the_home_shelf

__all__ = ["Account", "Accounts"]


@dataclass(frozen=True)
class Account:
    """One Account: its Google account's id, which never changes, and the name and email Google gave last."""

    id: str
    name: str
    email: str


# The permanent id of the one Group every session was held for before Groups could be made. It becomes the owner's,
# with its Enrolled voices, which are kept by that id.
_TRIAL = "trial"


class Accounts:
    """The Accounts kept in `database`, signed in to through `google`, each with its `credits`, their Groups' Enrolled
    voices kept on `voices`. The owner is the Account whose Google email is `owner_email`: the trial Group is that
    Account's, as its only Member, and it alone is offered Buy until Credits bought are paid with real money."""

    def __init__(
        self, database: FrontDeskDatabase, google: GoogleSignIn, owner_email: str, credits: Credits, voices: HomeShelf
    ) -> None:
        self._database = database
        self._google = google
        self._owner_email = owner_email
        self._credits = credits
        self._voices = voices
        with database.changing() as tables:
            # Only Google's id, name and email are kept of anyone.
            tables.execute("CREATE TABLE IF NOT EXISTS accounts (google_id TEXT PRIMARY KEY, name TEXT, email TEXT)")
            tables.execute(
                "CREATE TABLE IF NOT EXISTS sign_ins (mark TEXT PRIMARY KEY, google_id TEXT REFERENCES accounts)"
            )
            made = tables.execute("SELECT 1 FROM sqlite_master WHERE name = 'groups'").fetchone() is None
            tables.execute("CREATE TABLE IF NOT EXISTS groups (id TEXT PRIMARY KEY, name TEXT NOT NULL)")
            tables.execute(
                "CREATE TABLE IF NOT EXISTS members (group_id TEXT REFERENCES groups, google_id TEXT REFERENCES "
                "accounts, PRIMARY KEY (group_id, google_id))"
            )
            if made:
                # Made once, so it never comes back once gone.
                tables.execute("INSERT INTO groups VALUES (?, 'Trial')", (_TRIAL,))
            self._owner_joins_the_trial(tables)

    async def signed_in(self, mark: str) -> SignInState:
        found = self.account_of(mark)
        return SignedOut(self._google.client_id) if found is None else self._signed_in(mark, found)

    async def sign_in(self, google_id_token: str) -> SignInState:
        account = await self._google.account(google_id_token)
        if account is None:
            return SignedOut(self._google.client_id)
        mark = secrets.token_hex(32)
        with self._database.changing() as tables:
            # A later sign-in finds the Account by its Google id, and takes the name and email Google gives now.
            tables.execute(
                "INSERT INTO accounts VALUES (?, ?, ?) ON CONFLICT DO UPDATE SET name = excluded.name, "
                "email = excluded.email",
                (account.id, account.name, account.email),
            )
            tables.execute("INSERT INTO sign_ins VALUES (?, ?)", (mark, account.id))
            self._owner_joins_the_trial(tables)
        return self._signed_in(mark, Account(account.id, account.name, account.email))

    def _owner_joins_the_trial(self, tables: sqlite3.Connection) -> None:
        """Makes the owner's Account the trial Group's Member, once it exists, while the Group has none."""
        tables.execute(
            "INSERT INTO members SELECT ?, google_id FROM accounts WHERE email = ? AND EXISTS "
            "(SELECT 1 FROM groups WHERE id = ?) AND NOT EXISTS (SELECT 1 FROM members WHERE group_id = ?)",
            (_TRIAL, self._owner_email, _TRIAL, _TRIAL),
        )

    async def sign_out(self, mark: str) -> SignInState:
        with self._database.changing() as tables:
            tables.execute("DELETE FROM sign_ins WHERE mark = ?", (mark,))
        return SignedOut(self._google.client_id)

    def account_of(self, mark: str) -> Account | None:
        """The Account a Phone sending `mark` is signed in to, or None when it isn't signed in."""
        with self._database.changing() as tables:
            found = tables.execute(
                "SELECT google_id, name, email FROM sign_ins JOIN accounts USING (google_id) WHERE mark = ?", (mark,)
            ).fetchone()
        return None if found is None else Account(*found)

    def is_a_member(self, mark: str, group: str) -> bool:
        with self._database.changing() as tables:
            found = tables.execute(
                "SELECT 1 FROM sign_ins JOIN members USING (google_id) WHERE mark = ? AND group_id = ?", (mark, group)
            ).fetchone()
        return found is not None

    async def groups(self, mark: str) -> Groups:
        with self._database.changing() as tables:
            rows = tables.execute(
                "SELECT groups.id, groups.name FROM sign_ins JOIN members USING (google_id) "
                "JOIN groups ON groups.id = members.group_id WHERE mark = ? ORDER BY groups.rowid",
                (mark,),
            ).fetchall()
        return Groups(tuple(id_ for id_, _ in rows), tuple(name for _, name in rows))

    async def make_group(self, mark: str, name: str) -> GroupMade:
        account = self.account_of(mark)
        assert account is not None, "only a Phone signed in makes a Group"
        # A path-safe id, as the Group's Enrolled voices are kept in a folder named by it.
        made = GroupMade(secrets.token_hex(16), name.strip())
        with self._database.changing() as tables:
            tables.execute("INSERT INTO groups VALUES (?, ?)", (made.group, made.name))
            tables.execute("INSERT INTO members VALUES (?, ?)", (made.group, account.id))
        return made

    def group_name(self, group: str) -> str:
        """The name of the Group whose permanent id is `group`."""
        with self._database.changing() as tables:
            (name,) = tables.execute("SELECT name FROM groups WHERE id = ?", (group,)).fetchone()
        return str(name)

    def every_account(self) -> list[Account]:
        """Every Account, in the order they were first signed in to."""
        with self._database.changing() as tables:
            rows = tables.execute("SELECT google_id, name, email FROM accounts ORDER BY rowid").fetchall()
        return [Account(*row) for row in rows]

    def may_buy(self, mark: str, offer: str) -> bool:
        account = self.account_of(mark)
        return account is not None and self._offered_buy(account) and self._credits.offers(offer)

    async def buy(self, mark: str, offer: str) -> CheckoutOpened:
        account = self.account_of(mark)
        assert account is not None, "only a Phone signed in buys"
        return CheckoutOpened(await self._credits.checkout(account.id, offer))

    def _offered_buy(self, account: Account) -> bool:
        # While Stripe takes test cards, a stranger buying could run real GPUs on fake money.
        return self._credits.buying_is_live or account.email == self._owner_email

    def _signed_in(self, mark: str, account: Account) -> SignedIn:
        refundable = self._credits.refundable(account.id)
        return SignedIn(
            mark,
            account.name,
            dollars(self._credits.held(account.id)),
            dollars(refundable) if refundable > 0 else None,
            self._credits.history(account.id),
            self._credits.receipts(account.id),
            self._credits.buy_offers() if self._offered_buy(account) else (),
        )

    async def become_a_member(self, mark: str, group: str) -> BecomeAMemberAnswer:
        account = self.account_of(mark)
        assert account is not None, "only a Phone signed in becomes a Member"
        with self._database.changing() as tables:
            found = tables.execute("SELECT name FROM groups WHERE id = ?", (group,)).fetchone()
            if found is None:
                return MembershipRefused("This Group no longer exists.")
            # Becoming a Member again changes nothing.
            tables.execute("INSERT OR IGNORE INTO members VALUES (?, ?)", (group, account.id))
        return BecameAMember(group, found[0])

    async def delete(self, account: str) -> None:
        """Deletes the Account with the Google id `account`, its unused bought Credits refunded and its money record
        kept as no one's, and each Group it was the last Member of with its Enrolled voices; asked again, it finishes."""
        await self._credits.refund(account)
        with self._database.changing() as tables:
            emptied = [
                group
                for (group,) in tables.execute(
                    "SELECT group_id FROM members WHERE google_id = ? AND group_id NOT IN "
                    "(SELECT group_id FROM members WHERE google_id != ?)",
                    (account, account),
                )
            ]
        # Voices first, so a Group whose voices can't all be deleted yet is still there to delete them by.
        for group in emptied:
            await asyncio.to_thread(_forget_voices, self._voices, group)
        self._credits.keep_as_deleted(account)
        with self._database.changing() as tables:
            for group in emptied:
                tables.execute("DELETE FROM members WHERE group_id = ?", (group,))
                tables.execute("DELETE FROM groups WHERE id = ?", (group,))
            for table in ("members", "sign_ins", "accounts"):
                tables.execute(f"DELETE FROM {table} WHERE google_id = ?", (account,))


def _forget_voices(shelf: HomeShelf, group: str) -> None:
    """Deletes every Enrolled voice file of the Group whose permanent id is `group` on `shelf`."""
    files = on_the_home_shelf(shelf, group)
    for voice_id, kept in files.every().items():
        files.delete(voice_id, kept.version)
