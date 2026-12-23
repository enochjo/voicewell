"""The fake of Google sign-in, for tests."""

import json

from voicewell.front_desk.accounts.google_sign_in import GoogleAccount

# What starts every ID token the fake signs, so no made-up token passes for one.
SIGNED = "signed by the fake Google:"


class FakeGoogleSignIn:
    """Google's sign-in for the client `client_id`, which accepts only the ID tokens it signed itself, at any time."""

    def __init__(self, client_id: str) -> None:
        self.client_id = client_id

    def signed(self, account: GoogleAccount) -> str:
        """The ID token Google's sign-in button gives a Phone that signs in as `account`."""
        return SIGNED + json.dumps([self.client_id, account.id, account.name, account.email])

    async def account(self, id_token: str) -> GoogleAccount | None:
        if not id_token.startswith(SIGNED):
            return None
        client_id, google_id, name, email = json.loads(id_token.removeprefix(SIGNED))
        return GoogleAccount(google_id, name, email) if client_id == self.client_id else None
