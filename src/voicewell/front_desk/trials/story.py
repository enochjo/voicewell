from voicewell.shared.clock import Clock


class Story:
    def __init__(self, clock: Clock) -> None:
        self.clock = clock
        self.lines: list[str] = []
        self.faults: list[str] = []

    def tell(self, what: str) -> None:
        self.lines.append(f"{self.clock.now():%H:%M:%S} {what}")

    def fault(self, what: str) -> None:
        self.faults.append(what)
        self.tell(f"FAULT: {what}")
