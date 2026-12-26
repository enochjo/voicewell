import asyncio

import httpx2

from voicewell.faked_voicewell.served import served


async def _read_by_a_stranger() -> httpx2.Response:
    async with served(0, []) as voicewell, httpx2.AsyncClient() as nobodys_browser:
        return await nobodys_browser.get(f"{voicewell.address}/about/")


def test_anyone_can_read_the_privacy_policy_support_address_and_models_without_signing_in() -> None:
    page = asyncio.run(_read_by_a_stranger())

    assert page.status_code == httpx2.codes.OK
    for told in ('id="privacy"', "mailto:", "WeSpeaker"):
        assert told in page.text
