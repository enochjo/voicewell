"""The "can't go on" error. It knows nothing else of the Benchmark, so every module of it may use it."""


class Stopped(Exception):
    """Why a reading can't go on, in one short line of plain English, with nothing kept."""
