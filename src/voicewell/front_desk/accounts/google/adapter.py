"""The Google sign-in port's adapter: Google's tokeninfo endpoint, which checks an ID token's signature and expiry
(developers.google.com/identity/sign-in/web/backend-auth)."""

import httpx2

from voicewell.front_desk.accounts.google import GoogleAccount

TOKENINFO = "https://oauth2.googleapis.com/tokeninfo"
# Who signs Google's ID tokens, as Google names itself in them.
ISSUERS = {"accounts.google.com", "https://accounts.google.com"}
# How long Google is given to answer, in seconds; unmeasured.
WAIT_SECONDS = 15


class GoogleTokenInfo:
    """Keeps the Google sign-in port's promises by asking Google about each ID token, for the client `client_id`."""

    def __init__(self, client_id: str) -> None:
        self.client_id = client_id

    async def account(self, id_token: str) -> GoogleAccount | None:
        async with httpx2.AsyncClient(timeout=WAIT_SECONDS) as client:
            response = await client.get(TOKENINFO, params={"id_token": id_token})
        # Google refuses a token it didn't sign, or one expired, with a 400.
        if response.status_code == httpx2.codes.BAD_REQUEST:
            return None
        if not response.is_success:
            # raise_for_status would say the address, which holds the token, and so put a working sign-in in the log.
            raise ConnectionError(f"Google answered a sign-in with {response.status_code}")
        said = response.json()
        if said["aud"] != self.client_id or said["iss"] not in ISSUERS or said.get("email_verified") != "true":
            return None
        return GoogleAccount(said["sub"], said.get("name", said["email"]), said["email"])
