import functools
import io
import tarfile
from collections.abc import Mapping
from pathlib import Path

_CHECKOUT = Path(__file__).resolve().parents[3]


@functools.cache
def packed_code() -> bytes:
    return packed_code_with({})


def packed_code_with(files_beside_it: Mapping[str, bytes]) -> bytes:
    files = [_CHECKOUT / "pyproject.toml", _CHECKOUT / "uv.lock"]
    files += sorted(
        path for path in (_CHECKOUT / "src").rglob("*") if path.is_file() and "__pycache__" not in path.parts
    )
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        for path in files:
            tar.add(path, arcname=str(path.relative_to(_CHECKOUT)))
        for name, content in files_beside_it.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(content)
            tar.addfile(entry, io.BytesIO(content))
    return archive.getvalue()
