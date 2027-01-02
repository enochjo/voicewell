import ast
import re
import sys
from collections.abc import Iterator

import grimp
from checkout import ROOT

from voicewell.session import TURNS_BEFORE
from voicewell.shared.speech_models import CTC, LLM, PRECISIONS

_PAGE = ROOT / "phone_page/page/about/index.html"
_SESSION = "voicewell.session.main"
_CREDITED = re.compile(r'href="https://huggingface\.co/([^"]+)"')
_SENT_WITH_SPEECH = re.compile(r"what was said in the ([0-9]+) turns before")


def _breaches() -> list[str]:
    page = _PAGE.read_text()
    return [*_miscredited(page), *_missaid(page)]


def _missaid(page: str) -> Iterator[str]:
    said = _SENT_WITH_SPEECH.findall(" ".join(page.split()))
    if said != [str(TURNS_BEFORE)]:
        yield f"a session sends Anthropic what was said in the {TURNS_BEFORE} turns before, but the page says {said}"


def _miscredited(page: str) -> list[str]:
    modules = grimp.build_graph("voicewell", cache_dir=None).find_upstream_modules(_SESSION)
    loaded = {model for module in modules for model in _pinned_in(ast.parse(_source_of(module)))}
    loaded |= {
        model.download_for(maker).name for sizes in (CTC, LLM) for model in sizes.values() for maker in PRECISIONS
    }
    credited = set(_CREDITED.findall(page))
    return [
        *(f"a session loads {model}, which the page doesn't credit" for model in sorted(loaded - credited)),
        *(f"the page credits {model}, which no session loads" for model in sorted(credited - loaded)),
    ]


def _source_of(module: str) -> str:
    path = ROOT / "src" / module.replace(".", "/")
    door = path / "__init__.py"
    return (door if door.is_file() else path.with_suffix(".py")).read_text()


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
