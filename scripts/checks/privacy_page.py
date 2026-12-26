import ast
import re
import sys
from collections.abc import Iterator, Mapping

from checkout import ROOT

from voicewell.session import as_shipped
from voicewell.session.bubbles.telling_language import GLOTLID, share_a_script
from voicewell.session.config import shipped_config

_PAGE = ROOT / "phone_page/page/about/index.html"
_SESSION = ROOT / "src/voicewell/session"
_CREDITED = re.compile(r'href="https://huggingface\.co/([^"]+)"')
_SENT_WITH_SPEECH = re.compile(r"what was said in the ([a-z ]+) before")
_SECONDS_IN: Mapping[str, float] = {
    "minute": 60.0,
    "two minutes": 120.0,
    "three minutes": 180.0,
    "four minutes": 240.0,
    "five minutes": 300.0,
}


def _breaches() -> list[str]:
    page = _PAGE.read_text()
    return [*_miscredited(page), *_missaid(page)]


def _missaid(page: str) -> Iterator[str]:
    sent = shipped_config().translation.meeting_seconds
    said = _SENT_WITH_SPEECH.findall(" ".join(page.split()))
    if [_SECONDS_IN.get(length) for length in said] != [sent]:
        yield f"a session sends Anthropic what was said in the {sent:g} seconds before, but the page says {said}"


def _miscredited(page: str) -> list[str]:
    pinned = {model for path in _SESSION.rglob("*.py") for model in _pinned_in(ast.parse(path.read_text()))}
    loaded = pinned if share_a_script(as_shipped().may_hear) else pinned - {GLOTLID}
    credited = set(_CREDITED.findall(page))
    return [
        *(f"a session loads {model}, which the page doesn't credit" for model in sorted(loaded - credited)),
        *(f"the page credits {model}, which no session loads" for model in sorted(credited - loaded)),
    ]


def _pinned_in(module: ast.Module) -> Iterator[str]:
    named = {
        target.id.lstrip("_"): node.value.value
        for node in module.body
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    for name in named:
        if name.endswith("_REVISION"):
            yield named[name.removesuffix("_REVISION")]


if __name__ == "__main__":
    found = _breaches()
    print("\n".join(found))
    sys.exit(1 if found else 0)
