"""How Voicewell words an amount of money and a day."""

from datetime import datetime

__all__ = ["dollars", "worded_day"]


def dollars(cents: int) -> str:
    """`cents` as a person reads an amount of money, such as $5.00, or -$0.03 below nothing."""
    return f"{'-' if cents < 0 else ''}${abs(cents) // 100}.{abs(cents) % 100:02d}"


def worded_day(moment: datetime) -> str:
    """The day of `moment`, as a person reads it, such as 1 Jan 2026."""
    return f"{moment.day} {moment:%b %Y}"
