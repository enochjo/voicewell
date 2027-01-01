import json
from collections.abc import Mapping
from dataclasses import dataclass
from ipaddress import ip_address

import httpx2

from voicewell.shared.desk_link import NO_HAIKU
from voicewell.shared.translator import OpenAiCompatible, ToFillIn
from voicewell.shared.translator.forms import schema_of
from voicewell.shared.wire import read_others

__all__ = ["OpenAiServer"]

_MOST_TOKENS_THOUGHT = 2048
_OLLAMA_UNLOADS_AFTER_SECONDS = 300.0
_ASKED_WELL_BEFORE_SECONDS = 60.0
_RUN_BY_OTHERS_READY_FOR_SECONDS = 3600.0
_NAMES_AT_HOME = (".local", ".lan", ".home", ".internal", ".home.arpa", ".ts.net")
_HOW_TO_ANSWER = "\n\nAnswer with nothing but JSON that fits this schema:\n"
_NOT_EVERY_SERVER_TAKES: Mapping[str, tuple[str, ...]] = {
    "max_tokens": ("max_tokens",),
    "reasoning_effort": ("reasoning", "thinking"),
    "response_format": ("response_format", "response format", "json_schema"),
}


@dataclass(frozen=True)
class _Message:
    content: str | None


@dataclass(frozen=True)
class _Choice:
    finish_reason: str | None
    message: _Message


@dataclass(frozen=True)
class _Completed:
    choices: tuple[_Choice, ...]


class OpenAiServer:
    wait_seconds = 60.0
    haiku_used = NO_HAIKU

    def __init__(self, choice: OpenAiCompatible) -> None:
        self.model = choice.model
        self.address = _completions_at(choice.address)
        self.headers = {} if choice.api_key is None else {"Authorization": f"Bearer {choice.api_key}"}
        self.ready_for_seconds = (
            _OLLAMA_UNLOADS_AFTER_SECONDS - _ASKED_WELL_BEFORE_SECONDS
            if _is_at_home(choice.address)
            else _RUN_BY_OTHERS_READY_FOR_SECONDS
        )
        self.unloaded_by = _ollamas_unloading(choice) if _is_at_home(choice.address) else None
        self._not_taken: frozenset[str] = frozenset()

    def request(self, asked: ToFillIn[object]) -> Mapping[str, object]:
        schema, most_tokens = schema_of(asked.form), asked.most_tokens + _MOST_TOKENS_THOUGHT
        instructions = asked.instructions + _HOW_TO_ANSWER + json.dumps(schema)
        wished: dict[str, object] = {
            "max_tokens": most_tokens,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": schema},
            },
        }
        if not asked.thinks:
            wished["reasoning_effort"] = "none"
        return {
            "model": self.model,
            "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": asked.given},
            ],
            **{field: value for field, value in wished.items() if field not in self._not_taken},
            **({"max_completion_tokens": most_tokens} if "max_tokens" in self._not_taken else {}),
        }

    def refused(self, why: str) -> None:
        self._not_taken |= {
            field for field, names in _NOT_EVERY_SERVER_TAKES.items() if any(name in why.lower() for name in names)
        }

    def answer(self, response: str) -> str | None:
        (choice, *_) = read_others(response, _Completed).choices
        return None if choice.finish_reason == "length" else _json_in(choice.message.content or "")


def _completions_at(address: str) -> str:
    base = httpx2.URL(address.strip().rstrip("/"))
    return f"{base.copy_with(path='/v1') if base.path in ('', '/') else base}/chat/completions"


def _ollamas_unloading(choice: OpenAiCompatible) -> httpx2.Request:
    address = httpx2.URL(choice.address.strip()).copy_with(path="/api/generate", query=None)
    return httpx2.Request("POST", address, json={"model": choice.model, "keep_alive": 0})


def _is_at_home(address: str) -> bool:
    host = httpx2.URL(address.strip()).host
    try:
        return not ip_address(host).is_global
    except ValueError:
        return "." not in host or host.endswith(_NAMES_AT_HOME)


def _json_in(said: str) -> str:
    _, _, answer = said.rpartition("</think>")
    return answer[answer.find("{") : answer.rfind("}") + 1]
