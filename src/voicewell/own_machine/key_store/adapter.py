import sys

import keyring
from keyring.errors import KeyringError, NoKeyringError

from voicewell.own_machine.key_store import CantKeepKeys

__all__ = ["ThisMachinesKeyStore"]

_SERVICE = "Voicewell"


class ThisMachinesKeyStore:
    @property
    def called(self) -> str:
        return "your Keychain" if sys.platform == "darwin" else "your password store"

    def key_for(self, whom: str) -> str | CantKeepKeys | None:
        try:
            return keyring.get_password(_SERVICE, whom)
        except KeyringError as failed:
            return self._why(failed)

    def keep(self, key: str, *, whom: str) -> CantKeepKeys | None:
        try:
            keyring.set_password(_SERVICE, whom, key)
        except KeyringError as failed:
            return self._why(failed)
        return None

    def _why(self, failed: KeyringError) -> CantKeepKeys:
        if isinstance(failed, NoKeyringError):
            return CantKeepKeys("This machine has no password store.")
        return CantKeepKeys(f"Voicewell can't use {self.called} ({failed}).")
