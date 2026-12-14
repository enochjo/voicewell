"""The "can't go on" error. It knows nothing else of the Bench, so every part may use it."""


class Stopped(Exception):
    """Why a reading can't go on, in one short line of plain English, with nothing kept."""
