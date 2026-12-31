from voicewell.own_machine.key_store import CantKeepKeys


class FakeKeyStore:
    called = "your password store"

    def __init__(self) -> None:
        self.keys: dict[str, str] = {}

    def key_for(self, whom: str) -> str | None:
        return self.keys.get(whom)

    def keep(self, key: str, *, whom: str) -> None:
        self.keys[whom] = key


class NoKeyStore:
    called = "your password store"

    def key_for(self, _whom: str) -> CantKeepKeys:
        return CantKeepKeys("This machine has no password store.")

    def keep(self, _key: str, *, whom: str) -> CantKeepKeys:
        return self.key_for(whom)
