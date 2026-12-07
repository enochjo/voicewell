"""The "can't go on" error. It knows nothing else of the Bench, so every part may use it, a remake's GPU too."""


class Stopped(Exception):
    """Why a run or a remake can't go on and what to do, in plain English, with nothing kept."""
