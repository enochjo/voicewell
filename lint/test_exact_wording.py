from collections.abc import Sequence

import pytest

from lint.exact_wording import wordings_expected
from lint.test_rules import placed, rules_of

_SOURCE = placed(
    {
        "src/bread.py": 'def why(whose): return f"The bread for {whose} is nearly baked. Fetch it soon."',
        "page/oven.tsx": "const line = `The oven went cold.`;\nconst one = <p>Bakers may taste first</p>;",
        "page/about.html": "<p>Flour comes from <b>the miller's</b> own field.</p>",
    }
)


def _told(rows: str, *, check: str) -> str:
    return f"@pytest.mark.parametrize({rows})\ndef test_it(told, sent):\n    say(sent)\n    assert {check}"


@pytest.mark.parametrize(
    ("rules", "path", "body"),
    [
        (["wording"], "test_a.py", "assert late == Late('The bread for Ann is nearly baked. Fetch it soon.')"),
        (["wording"], "test_a.py", "assert f'{name} is nearly baked.' in late.why"),
        (["wording"], "test_a.py", "pytest.raises(SystemExit, match='Fetch it soon')"),
        (["wording"], "test_a.py", 'assert "the miller\'s own field" in page'),
        (["wording"], "test_a.py", _told("'told', ['is nearly baked']", check="told in shown")),
        (["wording"], "test_a.py", _told("('told', 'sent'), [('is nearly baked', 1)]", check="told in shown")),
        (["wording"], "a.test.ts", 'expect(shownOn(page)).toEqual({\n  line: "The oven went cold.",\n});'),
        (["wording"], "a.test.ts", 'expect(shown).toContain("may taste first");'),
        ([], "test_a.py", "assert 'Ann' in late.why"),
        ([], "test_a.py", "assert 'nearly baked' in late.why"),
        ([], "test_a.py", "terminal.types('Fetch it soon')"),
        ([], "test_a.py", "broken = 'echo The oven went cold.'\nassert said == 'The oven went cold.'"),
        ([], "test_a.py", _told("'sent', ['is nearly baked']", check="told in shown")),
        ([], "a.test.ts", 'const why = "The oven went cold.";\nexpect(shown(why)).toBe(why);'),
        ([], "a.test.ts", 'test("the oven went cold", () => {\n  expect(line).toEqual(something);\n});'),
    ],
)
def test_a_test_expects_no_sentence_of_the_programs(rules: Sequence[str], path: str, body: str) -> None:
    assert rules_of(wordings_expected(placed({path: body}), source=_SOURCE)) == rules
