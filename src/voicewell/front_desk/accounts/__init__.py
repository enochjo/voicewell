import secrets
from dataclasses import dataclass

from voicewell.front_desk.accounts.google import GoogleSignIn
from voicewell.front_desk.database import AccountId, Database

__all__ = ["Account", "Accounts"]


@dataclass(frozen=True)
class Account:
    id: AccountId
    name: str
    email: str


class Accounts:
    def __init__(self, database: Database, google: GoogleSignIn, owner_email: str) -> None:
        self._database = database
        self._google = google
        self._owner_email = owner_email
        with database.changing() as tables:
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
        return self._google.client_id

    async def sign_in(self, google_id_token: str) -> str | None:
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
        with self._database.changing() as tables:
            tables.execute("DELETE FROM sign_ins WHERE mark = ?", (mark,))

    def signed_in(self, mark: str) -> Account | None:
        found = self._database.read(
            "SELECT id, name, email FROM sign_ins JOIN accounts ON id = account WHERE mark = ?", mark
        )
        return Account(*found[0]) if found else None

    def is_the_owners(self, account: Account) -> bool:
        return account.email == self._owner_email

    def every(self) -> list[Account]:
        return [Account(*row) for row in self._database.read("SELECT id, name, email FROM accounts ORDER BY id")]

    def delete(self, account: AccountId) -> None:
        with self._database.changing() as tables:
            tables.execute("DELETE FROM accounts WHERE id = ?", (account,))
