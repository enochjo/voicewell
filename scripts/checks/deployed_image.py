import sys
import tomllib

from checkout import ROOT

_LEFT_OUT = "The Front desk's image can do without what no deployed program loads"


def _image_breaches() -> list[str]:
    ignored = set((ROOT / ".dockerignore").read_text().splitlines())
    contracts = tomllib.loads((ROOT / "lint/import-linter.toml").read_text())["tool"]["importlinter"]["contracts"]
    (left_out,) = (contract["forbidden_modules"] for contract in contracts if contract["name"] == _LEFT_OUT)
    places = (_place(module) for module in left_out)
    return [
        f"{place} would be in the Front desk's image: .dockerignore must leave it out, as no deployed program loads it"
        for place in places
        if place not in ignored
    ]


def _place(module: str) -> str:
    path = f"src/{module.replace('.', '/')}"
    return f"{path}/" if (ROOT / path / "__init__.py").is_file() else f"{path}.py"


if __name__ == "__main__":
    breaches = _image_breaches()
    for breach in breaches:
        print(breach)
    sys.exit(1 if breaches else 0)
