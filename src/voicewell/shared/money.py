from decimal import Decimal

__all__ = ["dollars", "dollars_of", "whole_dollars"]


def dollars(cents: int) -> str:
    return f"{'-' if cents < 0 else ''}${abs(cents) // 100}.{abs(cents) % 100:02d}"


def whole_dollars(cents: int) -> str:
    return f"${cents // 100}"


def dollars_of(amount: Decimal) -> str:
    return f"${amount:.2f}"
