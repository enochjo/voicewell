from dataclasses import dataclass, field

__all__ = ["Key"]


@dataclass(frozen=True)
class Key:
    in_the_clear: str = field(repr=False)
