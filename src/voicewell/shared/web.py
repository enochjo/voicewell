from collections.abc import AsyncGenerator, AsyncIterator, Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace

import httpx2

__all__ = ["Form", "Json", "NoAnswer", "Site", "Text"]

type _Asking = Mapping[str, str | int]


@dataclass(frozen=True)
class Form:
    fields: Mapping[str, str]


@dataclass(frozen=True)
class Json:
    holds: Mapping[str, object]


@dataclass(frozen=True)
class Text:
    text: str


@dataclass(frozen=True)
class NoAnswer:
    why: str


@dataclass(frozen=True)
class Site:
    address: str
    made: Callable[[], httpx2.AsyncBaseTransport]
    headers: Mapping[str, str]
    answers_within_seconds: float

    def saying(self, more: Mapping[str, str]) -> "Site":
        return replace(self, headers={**self.headers, **more})

    async def get(self, path: str, asking: _Asking) -> str:
        async with self._client() as client:
            return _accepted(await client.get(path, params=asking)).text

    async def post(self, path: str, sent: Form | Json | Text) -> str:
        async with self._client() as client:
            match sent:
                case Form(fields):
                    return _accepted(await client.post(path, data=fields)).text
                case Json(holds):
                    return _accepted(await client.post(path, json=holds)).text
                case Text(text):
                    return _accepted(await client.post(path, content=text)).text

    async def put(self, path: str, sent: Json) -> str:
        async with self._client() as client:
            return _accepted(await client.put(path, json=sent.holds)).text

    async def take_away(self, path: str) -> None:
        async with self._client() as client:
            answer = await client.delete(path)
        if answer.status_code != httpx2.codes.NOT_FOUND:
            _accepted(answer)

    @asynccontextmanager
    async def lines(self, path: str, asking: _Asking) -> AsyncGenerator[AsyncIterator[str], None]:
        async with self._client() as client, client.stream("GET", path, params=asking) as answer:
            if answer.is_error:
                await answer.aread()
            yield _accepted(answer).aiter_lines()

    async def status(self) -> int | NoAnswer:
        async with self._client() as client:
            try:
                return (await client.get("/")).status_code
            except httpx2.TransportError as failed:
                return NoAnswer(str(failed))

    def _client(self) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(
            base_url=self.address,
            headers=self.headers,
            transport=self.made(),
            timeout=self.answers_within_seconds,
        )


def _accepted(answer: httpx2.Response) -> httpx2.Response:
    return answer.raise_for_status()
