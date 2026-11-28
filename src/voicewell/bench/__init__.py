"""The Bench (ADR 22): plays the Scenarios' Test clip set, which is remade only by its own command.

Today a Bench run opens the set the code names, fetching it when this machine has none, and checks it against the
Scenarios' recipes; playing it through a session and scoring it come with the tickets after issue #70. Its commands
are in `voicewell.bench.commands`, and the install trial (ADR 62) sits beside them.
"""

from decimal import Decimal

from voicewell.bench.home_shelf import FakeHomeShelf
from voicewell.bench.scenarios import NOISY_ROOM, SCENARIOS, TEST_CLIP_SET, TYPICAL_TABLE
from voicewell.bench.test_clip_set import (
    AnswerLine,
    Ready,
    Recipe,
    SimulatedPhone,
    SourcePerson,
    Stopped,
    TestClip,
    Turn,
    Word,
    open_test_clip_set,
    remake_test_clip_set,
)

__all__ = [
    "NOISY_ROOM",
    "RENTAL_LIMIT",
    "SCENARIOS",
    "TEST_CLIP_SET",
    "TYPICAL_TABLE",
    "AnswerLine",
    "FakeHomeShelf",
    "Ready",
    "Recipe",
    "SimulatedPhone",
    "SourcePerson",
    "Stopped",
    "TestClip",
    "Turn",
    "Word",
    "open_test_clip_set",
    "remake_test_clip_set",
]

# The Rental limit (ADR 45): the most one Bench rental may be quoted to cost, in dollars, and still start without
# the owner's yes. The owner sets it, and changes it only in a pull request they merge.
RENTAL_LIMIT = Decimal("0.50")
