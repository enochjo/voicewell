import math
from collections.abc import Mapping
from dataclasses import dataclass

from voicewell.shared.desk_link import HAIKU, NO_HAIKU
from voicewell.shared.translator import ToFillIn
from voicewell.shared.translator.forms import schema_of
from voicewell.shared.wire import read_others

__all__ = ["AnthropicServer"]


@dataclass(frozen=True)
class _Usage:
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class _Block:
    type: str
    text: str | None


@dataclass(frozen=True)
class _Answered:
    usage: _Usage
    stop_reason: str
    content: tuple[_Block, ...]


class AnthropicServer:
    model = HAIKU
    address = "https://api.anthropic.com/v1/messages"
    wait_seconds = 300.0
    ready_for_seconds = math.inf
    unloaded_by = None

    def __init__(self, api_key: str) -> None:
        self.headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01"}
        self.haiku_used = NO_HAIKU

    def request(self, asked: ToFillIn[object]) -> Mapping[str, object]:
        return {
            "model": HAIKU,
            "max_tokens": asked.most_tokens,
            "thinking": {"type": "adaptive" if asked.thinks else "disabled"},
            "system": asked.instructions,
            "messages": [{"role": "user", "content": asked.given}],
            "output_config": {"format": {"type": "json_schema", "schema": schema_of(asked.form)}},
        }

    def refused(self, why: str) -> None:
        pass

    def answer(self, response: str) -> str | None:
        answered = read_others(response, _Answered)
        used = answered.usage
        self.haiku_used = self.haiku_used.and_more(used.input_tokens, output_tokens=used.output_tokens)
        if answered.stop_reason == "max_tokens":
            return None
        return "".join(block.text for block in answered.content if block.type == "text" and block.text is not None)
