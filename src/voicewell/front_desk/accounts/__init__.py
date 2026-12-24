"""Accounts: who each Phone is signed in as, with Google. All that is known of a person is here alone, so once their
Account is deleted, what other modules keep by its number is no one's."""

import secrets
from dataclasses import dataclass

from voicewell.front_desk.accounts.google import GoogleSignIn
from voicewell.front_desk.database import AccountId, Database

__all__ = ["Account", "Accounts"]


@dataclass(frozen=True)
class Account:
    """One Account, with the name and email Google gave when it was last signed in to."""

    id: AccountId
    name: str
    email: str


class Accounts:
    """The Accounts kept in `database`, signed in to through `google`."""

    def __init__(self, database: Database, google: GoogleSignIn) -> None:
        self._database = database
        self._google = google
        with database.changing() as tables:
            # Without AUTOINCREMENT, SQLite gives a deleted Account's number, and so its money, to the next one made.
            tables.execute(
                "CREATE TABLE IF NOT EXISTS accounts (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "google_id TEXT NOT NULL UNIQUE, name TEXT NOT NULL, email TEXT NOT NULL)"
            )
            tables.execute(
                "CREATE TABLE IF NOT EXISTS sign_ins (mark TEXT PRIMARY KEY, "
                "account INTEGER NOT NULL REFERENCES accounts ON DELETE CASCADE)"
            )

    @property
    def google_client_id(self) -> str:
        """The client the Phone page's Google sign-in button signs in for."""
        return self._google.client_id

    async def sign_in(self, google_id_token: str) -> str | None:
        """Signs a Phone in to the Account of whom Google signed `google_id_token` for, made at their first sign-in. Answers
        the mark `signed_in` knows the Phone by until it signs out, or None when Google signed no such token."""
        person = await self._google.account(google_id_token)
        if person is None:
            return None
        mark = secrets.token_hex(32)
        with self._database.changing() as tables:
            tables.execute(
                "INSERT INTO accounts (google_id, name, email) VALUES (?, ?, ?) ON CONFLICT (google_id) DO UPDATE SET "
                "name = excluded.name, email = excluded.email",
                (person.id, person.name, person.email),
            )
            tables.execute(
                "INSERT INTO sign_ins SELECT ?, id FROM accounts WHERE google_id = ?",
                (mark, person.id),
            )
        return mark

    def sign_out(self, mark: str) -> None:
        """Makes `mark` work nowhere any more."""
        with self._database.changing() as tables:
            tables.execute("DELETE FROM sign_ins WHERE mark = ?", (mark,))

    def signed_in(self, mark: str) -> Account | None:
        """The Account a Phone sending `mark` is signed in to."""
        found = self._database.read(
            "SELECT id, name, email FROM sign_ins JOIN accounts ON id = account WHERE mark = ?", mark
        )
        return Account(*found[0]) if found else None

    def every(self) -> list[Account]:
        """Every Account, in the order they were made."""
        return [Account(*row) for row in self._database.read("SELECT id, name, email FROM accounts ORDER BY id")]

    def delete(self, account: AccountId) -> None:
        """Forgets whose `account` was, on every Phone. Signing in again makes a new one."""
        with self._database.changing() as tables:
            tables.execute("DELETE FROM accounts WHERE id = ?", (account,))
