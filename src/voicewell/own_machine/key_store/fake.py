from voicewell.own_machine.key_store import CantKeepKeys


class FakeKeyStore:
    called = "your password store"

    def __init__(self) -> None:
        self.trouble: CantKeepKeys | None = None
        self._keys: dict[str, str] = {}

    def key_for(self, whom: str) -> str | CantKeepKeys | None:
        return self.trouble or self._keys.get(whom)

    def keep(self, key: str, *, whom: str) -> CantKeepKeys | None:
        if self.trouble is None:
            self._keys[whom] = key
        return self.trouble
