"""Voice files: each Group's folder of Enrolled voice files on the Home shelf, one file per voice by its id, reached
directly, or by a session through the Front desk, which reaches only its own Group's folder. Their content is Group
voices' to read; this module knows only where they are kept and how they travel."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from typing import TYPE_CHECKING, Protocol

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import BaseRoute, Route

from voicewell.home_shelf import HomeShelf, Kept
from voicewell.phone_link import NOT_LET_IN_STATUS

if TYPE_CHECKING:
    import httpx2

__all__ = ["VoiceFiles", "groups", "on_the_home_shelf", "through_the_front_desk", "voices_relay"]

# Where, at the Front desk, a session reaches its Group's voice files, and each one under it by its voice's id.
VOICES_PATH = "/session-voices"
# The status a change made only if unchanged since read is refused with.
REFUSED_STATUS = 412


class VoiceFiles(Protocol):
    """One Group's folder of voice files, by each voice's id, each keep of a file named by its version, as Group voices
    reads it; not a port, as both ways to it are Voicewell's own. Any ask of it may fail, as while it can't be reached."""

    def every(self) -> dict[str, Kept]:
        """Every file in the folder now, by its voice's id."""
        ...

    def create(self, voice_id: str, content: bytes) -> str | None:
        """Keeps `content` as `voice_id`'s file only if it has none: the new keep's version, or None if refused."""
        ...

    def replace(self, voice_id: str, content: bytes, version: str) -> str | None:
        """Keeps `content` as `voice_id`'s file only if its keep `version` is still there: the new keep's version, or
        None if refused, as when it was changed or deleted since."""
        ...

    def delete(self, voice_id: str, version: str) -> None:
        """Deletes `voice_id`'s file only if its keep `version` is still there, else leaves it as it is."""
        ...


def groups(shelf: HomeShelf) -> list[str]:
    """The permanent id of every Group with a voice file kept on `shelf`, sorted."""
    return sorted({name.split("/", 1)[0] for name in shelf.names("")})


def on_the_home_shelf(shelf: HomeShelf, group: str) -> VoiceFiles:
    """The folder on `shelf` of the Group whose permanent id is `group`, which reaches no other Group's."""
    return _InAFolder(shelf, f"{group}/")


class _InAFolder:
    """Keeps the store port's promises in `folder` on `shelf`."""

    def __init__(self, shelf: HomeShelf, folder: str) -> None:
        self._shelf = shelf
        self._folder = folder

    def every(self) -> dict[str, Kept]:
        return {name.removeprefix(self._folder): self._shelf.get(name) for name in self._shelf.names(self._folder)}

    def create(self, voice_id: str, content: bytes) -> str | None:
        return self._shelf.create(self._folder + voice_id, content)

    def replace(self, voice_id: str, content: bytes, version: str) -> str | None:
        return self._shelf.replace(self._folder + voice_id, content, version)

    def delete(self, voice_id: str, version: str) -> None:
        self._shelf.delete(self._folder + voice_id, version)


def voices_relay(shelf: HomeShelf, group_of: Callable[[Mapping[str, str]], Awaitable[str | None]]) -> list[BaseRoute]:
    """The Front desk's end, as routes of its web interface: each ask reaches only the folder on `shelf` of the Group
    `group_of` names for the headers it arrived with. One it names no Group for is refused and reaches nothing."""

    async def every(request: Request) -> Response:
        group = await group_of(request.headers)
        if group is None:
            return Response(status_code=NOT_LET_IN_STATUS)
        kept = await asyncio.to_thread(on_the_home_shelf(shelf, group).every)
        return JSONResponse(
            {voice_id: {"content": each.content.decode(), "version": each.version} for voice_id, each in kept.items()}
        )

    async def one(request: Request) -> Response:
        group = await group_of(request.headers)
        if group is None:
            return Response(status_code=NOT_LET_IN_STATUS)
        files = on_the_home_shelf(shelf, group)
        voice_id = request.path_params["voice_id"]
        version = request.headers.get("If-Match")
        if request.method == "DELETE":
            assert version is not None, "a session deletes only a keep it read"
            await asyncio.to_thread(files.delete, voice_id, version)
            return Response()
        content = await request.body()
        if version is None:
            saved = await asyncio.to_thread(files.create, voice_id, content)
        else:
            saved = await asyncio.to_thread(files.replace, voice_id, content, version)
        return Response(status_code=REFUSED_STATUS) if saved is None else JSONResponse({"version": saved})

    return [
        Route(VOICES_PATH, every, methods=["GET"]),
        Route(VOICES_PATH + "/{voice_id}", one, methods=["PUT", "DELETE"]),
    ]


def through_the_front_desk(front_desk: "httpx2.Client", headers: Mapping[str, str]) -> VoiceFiles:
    """A session's end: its Group's folder, reached through the Front desk `front_desk` reaches, each ask carrying
    `headers`, which hold the session's Shared secret. An ask the Front desk refuses or never answers fails."""
    return _ThroughTheFrontDesk(front_desk, dict(headers))


class _ThroughTheFrontDesk:
    """Keeps the store port's promises through the Front desk `front_desk` reaches, each ask carrying `headers`."""

    def __init__(self, front_desk: "httpx2.Client", headers: dict[str, str]) -> None:
        self._front_desk = front_desk
        self._headers = headers

    def every(self) -> dict[str, Kept]:
        response = self._front_desk.get(VOICES_PATH, headers=self._headers).raise_for_status()
        return {voice_id: Kept(each["content"].encode(), each["version"]) for voice_id, each in response.json().items()}

    def create(self, voice_id: str, content: bytes) -> str | None:
        return self._saved(self._front_desk.put(_path(voice_id), content=content, headers=self._headers))

    def replace(self, voice_id: str, content: bytes, version: str) -> str | None:
        headers = self._headers | {"If-Match": version}
        return self._saved(self._front_desk.put(_path(voice_id), content=content, headers=headers))

    def delete(self, voice_id: str, version: str) -> None:
        self._front_desk.delete(_path(voice_id), headers=self._headers | {"If-Match": version}).raise_for_status()

    def _saved(self, response: "httpx2.Response") -> str | None:
        if response.status_code == REFUSED_STATUS:
            return None
        version = response.raise_for_status().json()["version"]
        assert isinstance(version, str)
        return version


def _path(voice_id: str) -> str:
    return f"{VOICES_PATH}/{voice_id}"
