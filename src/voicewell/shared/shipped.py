from pathlib import Path


def shipped_beside(module_file: str, *, name: str) -> str:
    return Path(module_file).with_name(name).read_text(encoding="utf-8")
