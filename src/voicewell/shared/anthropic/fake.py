import json
from collections.abc import Callable, Mapping

from voicewell.shared.anthropic import HaikuFailed, ToFillIn
from voicewell.shared.desk_link import HAIKU, HaikuUse
from voicewell.shared.wire import json_schema, read_answer


class FakeAnthropic:
    def __init__(self, answers: Mapping[str, Callable[[str], Mapping[str, object] | None]]) -> None:
        self.used = HaikuUse(HAIKU, 0, 0)
        self._answers = answers

    async def fill_in[Form](self, asked: ToFillIn[Form]) -> Form:
        schema = json.dumps(json_schema(asked.form))
        (answer,) = (answer for field, answer in self._answers.items() if f'"{field}"' in schema)
        written = answer(asked.given)
        if written is None:
            raise HaikuFailed("the fake Haiku gave no answer")
        return read_answer(json.dumps(written), asked.form)
