"""A Receipt as the Front desk hands it to a Phone page: one figure per line the page shows, each worded short."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Receipt:
    """One session's Receipt, one figure per line the Phone page shows, each worded short, such as Thu 1 Jan,
    RTX A5000 · $0.60/hour, 4 min, $0.13 or 3,000,000 · $0.10/M; and whether it ended as the Host's Credits ran out."""

    date: str
    computer: str
    start_up: str
    session: str
    computer_cost: str
    tokens_in: str
    tokens_out: str
    translation_cost: str
    total: str
    credits_before: str
    credits_after: str
    out_of_credits: bool
