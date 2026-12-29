from dataclasses import dataclass

from voicewell.front_desk.accounts.google import GoogleAccount, NotFromGoogle
from voicewell.shared.wire import read_any_version, written

_SIGNED = "signed by the fake Google:"


@dataclass(frozen=True)
class _Signed:
    client_id: str
    account: GoogleAccount


class FakeGoogleSignIn:
    def __init__(self, client_id: str) -> None:
        self.client_id = client_id

    def signed(self, account: GoogleAccount) -> str:
        return _SIGNED + written(_Signed(self.client_id, account))

    async def account(self, id_token: str) -> GoogleAccount | NotFromGoogle:
        if not id_token.startswith(_SIGNED):
            return NotFromGoogle()
        signed = read_any_version(id_token.removeprefix(_SIGNED), _Signed)
        return signed.account if signed.client_id == self.client_id else NotFromGoogle()
