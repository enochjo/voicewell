"""The Scenarios the Bench plays, by their recipes, and the Test clip set made from them (ADR 140)."""

from dataclasses import replace

from voicewell.bench.clip_set.definitions import Recipe
from voicewell.bench.clip_set.storage import TestClipSet

# 131 people, 57 of them women (ADR 140). A second meeting of a set adds speech but no voice.
SOURCE_MEETINGS = (
    "EN2001a", "EN2002a", "EN2002b", "EN2003a", "EN2004a", "EN2005a", "EN2006a", "EN2009d",
    "ES2002b", "ES2003b", "ES2004b", "ES2005b", "ES2006b", "ES2007c", "ES2008a", "ES2009c",
    "ES2010c", "ES2011b", "ES2012b", "ES2013b", "ES2014b", "ES2015b", "ES2016b",
    "IS1000b", "IS1001b", "IS1002b", "IS1003b", "IS1004b", "IS1005b", "IS1006b", "IS1007c", "IS1008b", "IS1009b",
    "TS3003b", "TS3003c",
)  # fmt: skip

# Every range below is an unmeasured starting value from the spec (#45, #58), judged by listening (ADR 103).
# About 30 clips of about 2 minutes each, the starting size (spec #58, story 38).

TYPICAL_TABLE = Recipe(
    scenario="Typical table",
    seed=20261128,
    clips=30,
    clip_seconds=120.0,
    source_meetings=SOURCE_MEETINGS,
    people=(8, 10),
    phones=(6, 8),
    overlap_share=(0.10, 0.15),
    longest_turn_seconds=60.0,
    backchannel_share=0.3,
    few_lines_people=(0, 0),
    room_metres=((5.0, 8.0), (4.0, 6.0), (2.5, 3.2)),
    reverberation_seconds=(0.3, 0.5),
    far_people=(0, 0),
    far_from_phones_metres=(1.5, 3.0),
    talker_level_db=(-4.0, 4.0),
    quiet_talkers=(0, 0),
    quiet_talker_db=(-12.0, -8.0),
    room_noise_db=(-45.0, -35.0),
    other_tables=(0, 0),
    other_table_db=(-3.0, 3.0),
    clatter_per_minute=(0.0, 0.0),
    door_per_minute=(0.0, 0.0),
    clatter_db=(-6.0, 6.0),
    phone_sensitivity_db=(-3.0, 3.0),
    phone_hiss_dbfs=(-75.0, -65.0),
    phone_offset_seconds=(-0.08, 0.21),
    phone_drift_ppm=(-100.0, 100.0),
    timing_check_round_trip_seconds=(0.02, 0.2),
    late_phones_share=0.5,
    late_phones=(1, 3),
    late_by_clip_share=(0.05, 0.5),
    gap_share=0.3,
    gap_seconds=(0.5, 3.0),
)

# Each other Scenario is the Typical table with one hard thing turned up (ADR 140).

TALKING_OVER_EACH_OTHER = replace(
    TYPICAL_TABLE,
    scenario="Talking over each other",
    seed=20261129,
    overlap_share=(0.30, 0.40),
    longest_turn_seconds=8.0,
    backchannel_share=0.6,
)

# 12 people, two or three of whom say only a line or two.
BIG_TABLE = replace(
    TYPICAL_TABLE,
    scenario="Big table",
    seed=20261130,
    people=(12, 12),
    few_lines_people=(2, 3),
    room_metres=((7.0, 9.0), (5.0, 7.0), (2.5, 3.2)),
)

NO_PHONE_NEARBY = replace(
    TYPICAL_TABLE,
    scenario="No Phone nearby",
    seed=20261131,
    far_people=(3, 4),
    quiet_talkers=(1, 1),
    room_metres=((8.0, 10.0), (6.0, 8.0), (2.5, 3.2)),
)

NOISY_ROOM = replace(
    TYPICAL_TABLE,
    scenario="Noisy room",
    seed=20261132,
    other_tables=(2, 4),
    clatter_per_minute=(4.0, 10.0),
    door_per_minute=(0.5, 1.5),
    room_metres=((10.0, 14.0), (8.0, 11.0), (2.8, 3.5)),
)

# A large hall with hard walls.
ECHOEY_ROOM = replace(
    TYPICAL_TABLE,
    scenario="Echoey room",
    seed=20261133,
    room_metres=((14.0, 22.0), (9.0, 15.0), (5.0, 8.0)),
    reverberation_seconds=(1.2, 1.8),
)

# Crediting measured where it is weakest.
SHORT_REPLIES = replace(
    TYPICAL_TABLE,
    scenario="Short replies",
    seed=20261134,
    backchannel_share=1.0,
)

# Resting Scenarios too.
SCENARIOS = (
    TYPICAL_TABLE, TALKING_OVER_EACH_OTHER, BIG_TABLE, NO_PHONE_NEARBY, NOISY_ROOM, ECHOEY_ROOM, SHORT_REPLIES
)  # fmt: skip

# Kept whole in the set, unplayed (ADR 144).
RESTING = (NO_PHONE_NEARBY, NOISY_ROOM, ECHOEY_ROOM)

# Remaking the set records the new one here, with the recipes it was made from (ADR 140).
TEST_CLIP_SET = "6ba4805a70386db0cb8164eba6a462176ccb479951f2cb55b8c6495d9827d79a"

# The Fitting clip set (map #674): clips the scorers are fitted on, made by the same recipes from the 10 Source meetings
# on the Mac the Bench never uses, which share no person with it (#675): 40 people, 2 of them women. 15 clips of each
# Scenario a Quick look plays, each with a seed of its own. The Bench never plays it.
FITTING_MEETINGS = (
    "TS3004b", "TS3005b", "TS3006b", "TS3007b", "TS3008b", "TS3009b", "TS3010b", "TS3011b", "TS3012b", "IB4003",
)  # fmt: skip
FITTING_SCENARIOS = tuple(
    replace(recipe, seed=recipe.seed + 1000, clips=15, source_meetings=FITTING_MEETINGS)
    for recipe in (TYPICAL_TABLE, TALKING_OVER_EACH_OTHER, BIG_TABLE, SHORT_REPLIES)
)

# scripts/bench remake --fitting records the new one here.
FITTING_CLIP_SET = "e04b98db5fbc05672c4b1b1e93f004f2cb5d1b0a227efd5e7634addba7551290"


def recipes_of(fingerprint: str) -> tuple[Recipe, ...]:
    """The recipes the clip set `fingerprint` was made from: the Fitting clip set's, else the Test clip set's."""
    return FITTING_SCENARIOS if fingerprint == FITTING_CLIP_SET else SCENARIOS


class QuickLook:
    """A Quick look (ADR 144) of `test_clip_set`: `test_clips` are the first 3 of each Scenario that isn't Resting, by
    Scenario, and `plain_talk` the Typical table's of them, all a translated run plays: translation is judged on plain
    talk alone, so its run stays short."""

    def __init__(self, test_clip_set: TestClipSet) -> None:
        resting = {recipe.scenario for recipe in RESTING}
        self.test_clip_set = test_clip_set
        self.test_clips = {
            scenario: clips for scenario, clips in test_clip_set.first(3).items() if scenario not in resting
        }
        self.plain_talk = {
            scenario: clips for scenario, clips in self.test_clips.items() if scenario == TYPICAL_TABLE.scenario
        }


class EveryClip:
    """All of `test_clip_set`'s clips, by Scenario, as `scripts/bench remake-hearings --fitting` hears them."""

    def __init__(self, test_clip_set: TestClipSet) -> None:
        self.test_clip_set = test_clip_set
        self.test_clips = test_clip_set.first(max(recipe.clips for recipe in FITTING_SCENARIOS + SCENARIOS))
