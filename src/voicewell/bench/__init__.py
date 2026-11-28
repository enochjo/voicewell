"""The Bench (ADR 22): today only the one-off trial that installs the GPU listener's models on a real GPU (ADR 57)."""

from decimal import Decimal

__all__ = ["RENTAL_LIMIT"]

# The Rental limit (ADR 45): the most one Bench rental may be quoted to cost, in dollars, and still start without
# the owner's yes. The owner sets it, and changes it only in a pull request they merge.
RENTAL_LIMIT = Decimal("0.50")
