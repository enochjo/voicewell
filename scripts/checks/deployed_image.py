import sys
from collections.abc import Iterator
from pathlib import PurePath

import grimp
from checkout import ROOT, kept_files

_DEPLOYED = ("voicewell.front_desk.main", "voicewell.front_desk.command", "voicewell.session.main")


def _image_breaches() -> Iterator[str]:
    loaded, left_out = _loaded(), _left_out()
    for path in map(PurePath, kept_files()):
        if path.parts[0] != "src":
            continue
        is_left_out = not left_out.isdisjoint((path, *path.parents))
        if _module(path) in loaded:
            if is_left_out:
                yield f"{path} is missing from the image, though a deployed program loads it"
        elif not is_left_out:
            yield f"{path} is in the image, though no deployed program loads it"


def _loaded() -> set[str]:
    graph = grimp.build_graph("voicewell", cache_dir=None)
    loaded: set[str] = set()
    to_follow = [*_DEPLOYED]
    while to_follow:
        module = to_follow.pop()
        if module and module not in loaded:
            loaded.add(module)
            to_follow += [module.rpartition(".")[0], *graph.find_modules_directly_imported_by(module)]
    return loaded


def _left_out() -> set[PurePath]:
    patterns = [line for line in (ROOT / ".dockerignore").read_text().splitlines() if line.startswith("src/")]
    return {PurePath(path.relative_to(ROOT)) for pattern in patterns for path in ROOT.glob(pattern)}


def _module(path: PurePath) -> str:
    is_a_module = path.suffix == ".py" and path.name != "__init__.py"
    return ".".join((path.with_suffix("") if is_a_module else path.parent).parts[1:])


if __name__ == "__main__":
    breaches = list(_image_breaches())
    print("\n".join(breaches))
    sys.exit(1 if breaches else 0)
