import json
from collections.abc import Callable, Mapping

from voicewell.shared.anthropic import ToFillIn
from voicewell.shared.anthropic.forms import schema_of
from voicewell.shared.desk_link import HAIKU, HaikuUse
from voicewell.shared.wire import read_others


class FakeAnthropic:
    def __init__(self, answers: Mapping[str, Callable[[str], Mapping[str, object] | None]]) -> None:
        self.used = HaikuUse(HAIKU, 0, 0)
        self._answers = answers

    async def fill_in[Form](self, asked: ToFillIn[Form]) -> Form | None:
        schema = json.dumps(schema_of(asked.form))
        (answer,) = (answer for field, answer in self._answers.items() if f'"{field}"' in schema)
        written = answer(asked.given)
        return None if written is None else read_others(json.dumps(written), asked.form)
