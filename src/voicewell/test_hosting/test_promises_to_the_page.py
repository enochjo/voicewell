import asyncio
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import httpx2
import pytest

from voicewell.faked_voicewell.served_at_home import served_at_home
from voicewell.front_desk.website import asks
from voicewell.shared.wire import kind_of
from voicewell.test_front_desk.evening import Voicewell, a_key, on_an_evening
from voicewell.test_hosting.hosts import Host, someones_own_machine, voicewell_stream

type _Fields = Mapping[str, object]


@dataclass(frozen=True)
class Script:
    promise: str
    hosts: Sequence[str]
    steps: Sequence[Mapping[str, object]]


_TOLD = json.loads(Path(__file__).with_name("promises_to_the_page.json").read_text())
_SCRIPTS = tuple(Script(**each) for each in _TOLD)
_PATHS: Mapping[object, str] = {kind_of(ask.asked): ask.path for ask in asks.ASKS}


def _promised_by(host: str) -> pytest.MarkDecorator:
    scripts = [script for script in _SCRIPTS if host in script.hosts]
    return pytest.mark.parametrize("script", scripts, ids=[script.promise for script in scripts])


def _is_a_name(value: object) -> bool:
    return isinstance(value, str) and value.startswith("<")


class _Names:
    def __init__(self, known: Mapping[str, object]) -> None:
        self._stood_for = dict(known)

    def filled_into(self, asked: _Fields) -> _Fields:
        return {field: self._filled(value) if _is_a_name(value) else value for field, value in asked.items()}

    def fit(self, expected: object, *, answer: object) -> bool:
        if _is_a_name(expected):
            return self._fits(str(expected), answer)
        if isinstance(expected, list):
            return (
                isinstance(answer, list)
                and len(answer) == len(expected)
                and all(self.fit(each, answer=given) for each, given in zip(expected, answer, strict=True))
            )
        if isinstance(expected, dict):
            return isinstance(answer, dict) and all(
                field in answer and self.fit(value, answer=answer[field]) for field, value in expected.items()
            )
        return expected == answer

    def _filled(self, name: object) -> object:
        return self._stood_for.setdefault(str(name), a_key(str(name)))

    def _fits(self, name: str, answer: object) -> bool:
        if name not in self._stood_for and answer not in self._stood_for.values():
            self._stood_for[name] = answer
        return self._stood_for.get(name) == answer


async def _first_broken(script: Script, host: Host) -> object:
    names = _Names(host.names)
    for step in script.steps:
        happens, asked = step.get("happens"), step.get("asks")
        if isinstance(asked, dict):
            said = await host.answer(_PATHS[asked["kind"]], body=json.dumps(names.filled_into(asked)))
            if said.status_code != httpx2.codes.OK or not names.fit(step["answer"], answer=said.json()):
                return {**step, "but_answered": said.text}
        else:
            await host.happenings[str(happens)]()
    return None


@pytest.fixture
def v(tmp_path: Path) -> Voicewell:
    return Voicewell(tmp_path)


@_promised_by("voicewell.stream")
@on_an_evening
async def test_voicewell_stream_keeps_its_promises_to_the_page(v: Voicewell, script: Script) -> None:
    assert await _first_broken(script, await voicewell_stream(v)) is None


@_promised_by("a Local session")
def test_someones_own_machine_keeps_its_promises_to_the_page(tmp_path: Path, script: Script) -> None:
    async def played() -> object:
        async with (
            served_at_home(0, [], kept_in=tmp_path) as voicewell,
            httpx2.AsyncClient(base_url=voicewell.address) as web,
        ):
            return await _first_broken(script, someones_own_machine(voicewell, web))

    assert asyncio.run(played()) is None
