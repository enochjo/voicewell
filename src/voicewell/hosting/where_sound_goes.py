__all__ = ["to_be_captions", "where_sound_goes"]


def where_sound_goes(computer: str, *, words_go: str) -> str:
    return f"What your mic hears goes to {computer}, which writes down who says what. The words go {words_go}."


def to_be_captions(written_by: str) -> str:
    return f"to {written_by} to be written as captions"
