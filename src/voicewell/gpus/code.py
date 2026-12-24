"""The code a rented GPU runs, packed for it to fetch."""

import functools
import io
import tarfile
from pathlib import Path

_CHECKOUT = Path(__file__).resolve().parents[3]


@functools.cache
def packed_code() -> bytes:
    """The project files and code this program itself runs from, as one .tar.gz for a rented GPU to fetch."""
    files = [_CHECKOUT / "pyproject.toml", _CHECKOUT / "uv.lock"]
    files += sorted(
        path for path in (_CHECKOUT / "src").rglob("*") if path.is_file() and "__pycache__" not in path.parts
    )
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        for path in files:
            tar.add(path, arcname=str(path.relative_to(_CHECKOUT)))
    return archive.getvalue()
