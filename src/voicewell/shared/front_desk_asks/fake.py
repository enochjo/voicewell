"""The fake of an ended session's port to the Front desk, for tests."""

from voicewell.shared.front_desk_asks import SessionReport


class FakeSessionReports:
    """A Front desk that answers a session's report only while `reachable`. `answered` holds each it answered."""

    def __init__(self) -> None:
        self.reachable = True
        self.answered: list[SessionReport] = []

    async def report(self, made: SessionReport) -> bool:
        if self.reachable:
            self.answered.append(made)
        return self.reachable
