from dataclasses import dataclass

from voicewell.front_desk.accounts.google import GoogleAccount
from voicewell.shared.wire import read_exactly, written

_SIGNED = "signed by the fake Google:"


@dataclass(frozen=True)
class _Signed:
    client_id: str
    id: str
    name: str
    email: str


class FakeGoogleSignIn:
    def __init__(self, client_id: str) -> None:
        self.client_id = client_id

    def signed(self, account: GoogleAccount) -> str:
        return _SIGNED + written(_Signed(self.client_id, account.id, account.name, account.email))

    async def account(self, id_token: str) -> GoogleAccount | None:
        if not id_token.startswith(_SIGNED):
            return None
        said = read_exactly(id_token.removeprefix(_SIGNED), _Signed)
        if said is None or said.client_id != self.client_id:
            return None
        return GoogleAccount(said.id, said.name, said.email)
