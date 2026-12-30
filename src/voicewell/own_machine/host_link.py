import secrets
from pathlib import Path

from voicewell.hosting.page_asks import SignInMark
from voicewell.own_machine.private_files import kept, write_privately

__all__ = ["make_a_new_secret", "secret_of_the_host_link"]

_FILE_NAME = "host-secret"


def secret_of_the_host_link(folder: Path) -> SignInMark:
    return SignInMark(kept(folder / _FILE_NAME, _new).decode())


def make_a_new_secret(folder: Path) -> None:
    write_privately(folder / _FILE_NAME, _new())


def _new() -> bytes:
    return secrets.token_urlsafe(32).encode()
