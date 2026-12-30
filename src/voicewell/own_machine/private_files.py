import os
from collections.abc import Callable
from pathlib import Path
from tempfile import NamedTemporaryFile

__all__ = ["kept", "private_folder", "write_privately"]


def private_folder(path: Path) -> Path:
    path.mkdir(mode=0o700, exist_ok=True)
    path.chmod(0o700)
    return path


def write_privately(path: Path, whole: bytes) -> None:
    with NamedTemporaryFile(dir=path.parent, delete=False) as new:
        new.write(whole)
        new.flush()
        os.fsync(new.fileno())
    Path(new.name).replace(path)


def kept(path: Path, made: Callable[[], bytes]) -> bytes:
    if not path.exists():
        write_privately(path, made())
    path.chmod(0o600)
    return path.read_bytes()
