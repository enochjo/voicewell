import sys
import tomllib

import grimp
from checkout import ROOT


def _breaches() -> list[str]:
    graph = grimp.build_graph("voicewell", cache_dir=None)
    named = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["voicewell"]["seams"]["interfaces"]
    interfaces = {module for expression in named for module in graph.find_matching_modules(expression)}
    ports = {module.removesuffix(".fake") for module in graph.modules if module.endswith(".fake")}
    tests = [
        module
        for module in graph.modules
        if module.rpartition(".")[2].startswith("test_") and not graph.find_children(module)
    ]
    programs = {test: test.replace(".test_", ".", 1).partition(".test_")[0] for test in tests}
    return sorted(
        [
            *(f"{test} is named for no program beside it" for test in tests if programs[test] not in graph.modules),
            *(
                f"{test} -> {imported}, which is no interface"
                for test in tests
                for imported in graph.find_modules_directly_imported_by(test) - interfaces - ports
            ),
            *(
                f"{test} -> {imported}, which starts another program. Move the test beside that one"
                for test in tests
                for imported in graph.find_modules_directly_imported_by(test)
                if imported.endswith((".main", ".command")) and not imported.startswith(f"{programs[test]}.")
            ),
        ]
    )


if __name__ == "__main__":
    found = _breaches()
    print("\n".join(found))
    sys.exit(1 if found else 0)
