"""The code a rented GPU runs, packed for it to fetch: the same for a session's GPU and a Benchmark job's."""

import io
import tarfile
from pathlib import Path


def packed_code(checkout: Path) -> bytes:
    """What a rented GPU runs: the checkout's project files and code, as one .tar.gz for it to fetch."""
    files = [checkout / "pyproject.toml", checkout / "uv.lock"]
    files += sorted(
        path for path in (checkout / "src").rglob("*") if path.is_file() and "__pycache__" not in path.parts
    )
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        for path in files:
            tar.add(path, arcname=str(path.relative_to(checkout)))
    return archive.getvalue()
