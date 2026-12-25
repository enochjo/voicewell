import sys
import tomllib

import grimp
from checkout import ROOT


def breaches() -> list[str]:
    graph = grimp.build_graph("voicewell", cache_dir=None)
    named = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["voicewell"]["seams"]["interfaces"]
    interfaces = {module for expression in named for module in graph.find_matching_modules(expression)}
    ports = {module.removesuffix(".fake") for module in graph.modules if module.endswith(".fake")}
    tests = [module for module in graph.modules if module.rpartition(".")[2].startswith("test_")]
    return sorted(
        f"{test} -> {imported}, which is no interface"
        for test in tests
        if not graph.find_children(test)
        for imported in graph.find_modules_directly_imported_by(test) - interfaces - ports
    )


if __name__ == "__main__":
    found = breaches()
    print("\n".join(found))
    sys.exit(1 if found else 0)
