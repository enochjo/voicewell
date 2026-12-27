from pathlib import Path

__all__ = ["ROOMS", "Stopped"]

ROOMS = Path("benchmark-data/rooms")


class Stopped(Exception):
    pass
