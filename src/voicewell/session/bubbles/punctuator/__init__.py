from dataclasses import dataclass
from typing import Literal, Protocol

__all__ = ["Case", "Mark", "Punctuator", "Written"]

type Case = Literal["lower", "capitalised", "upper"]
type Mark = Literal["", ".", ",", "?"]


@dataclass(frozen=True)
class Written:
    case: Case
    mark: Mark


class Punctuator(Protocol):
    def written(self, words: tuple[str, ...]) -> tuple[Written, ...]: ...
