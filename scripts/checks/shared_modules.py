import sys

import grimp

_SHARED = "voicewell.shared"


def _breaches() -> list[str]:
    graph = grimp.build_graph("voicewell", cache_dir=None)
    found = []
    for module in sorted(graph.find_children(_SHARED)):
        whole = {module, *graph.find_descendants(module)}
        importers = {user for part in whole for user in graph.find_modules_that_directly_import(part)}
        folders = {user.split(".")[1] for user in importers}
        users = sorted(folder for folder in folders if folder != "shared" and not folder.startswith("test_"))
        if len(users) < 2:
            found.append(f"{module} is used only by {''.join(users) or 'other shared modules or tests'}")
    return found


if __name__ == "__main__":
    found = _breaches()
    print("\n".join(found))
    sys.exit(1 if found else 0)
