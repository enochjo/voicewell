import json

from voicewell.front_desk.accounts.google import GoogleAccount

_SIGNED = "signed by the fake Google:"


class FakeGoogleSignIn:
    def __init__(self, client_id: str) -> None:
        self.client_id = client_id

    def signed(self, account: GoogleAccount) -> str:
        return _SIGNED + json.dumps([self.client_id, account.id, account.name, account.email])

    async def account(self, id_token: str) -> GoogleAccount | None:
        if not id_token.startswith(_SIGNED):
            return None
        client_id, google_id, name, email = json.loads(id_token.removeprefix(_SIGNED))
        return GoogleAccount(google_id, name, email) if client_id == self.client_id else None
