import httpx2

from voicewell.front_desk.accounts.google import GoogleAccount

TOKENINFO = "https://oauth2.googleapis.com/tokeninfo"
ISSUERS = {"accounts.google.com", "https://accounts.google.com"}
WAIT_SECONDS = 15


class GoogleTokenInfo:
    def __init__(self, client_id: str) -> None:
        self.client_id = client_id

    async def account(self, id_token: str) -> GoogleAccount | None:
        async with httpx2.AsyncClient(timeout=WAIT_SECONDS) as client:
            response = await client.get(TOKENINFO, params={"id_token": id_token})
        if response.status_code == httpx2.codes.BAD_REQUEST:
            return None
        if not response.is_success:
            raise ConnectionError(f"Google answered a sign-in with {response.status_code}")
        said = response.json()
        if said["aud"] != self.client_id or said["iss"] not in ISSUERS or said.get("email_verified") != "true":
            return None
        return GoogleAccount(said["sub"], said.get("name", said["email"]), said["email"])
