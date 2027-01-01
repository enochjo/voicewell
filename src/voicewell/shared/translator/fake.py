import json
from collections.abc import Callable, Mapping

from voicewell.shared.desk_link import NO_HAIKU
from voicewell.shared.translator import NoAnswer, ToFillIn
from voicewell.shared.translator.forms import schema_of
from voicewell.shared.wire import read_others


class FakeTranslator:
    def __init__(self, answers: Mapping[str, Callable[[str], Mapping[str, object] | None]]) -> None:
        self.haiku_used = NO_HAIKU
        self._answers = answers

    async def made_ready(self) -> NoAnswer | None:
        return None

    async def let_go(self) -> None:
        pass

    async def fill_in[Form](self, asked: ToFillIn[Form]) -> Form | None:
        schema = json.dumps(schema_of(asked.form))
        (answer,) = (answer for field, answer in self._answers.items() if f'"{field}"' in schema)
        written = answer(asked.given)
        return None if written is None else read_others(json.dumps(written), asked.form)
