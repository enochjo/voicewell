"""The Scenarios the Bench plays, by their recipes, and the Test clip set made from them (ADR 140)."""

from dataclasses import replace

from voicewell.bench.replaying import Recipe

# The Source meetings every Scenario draws from: one meeting from each of AMI's sets recorded in Edinburgh and at
# IDIAP, and two from a set recorded at TNO, holding 131 people, 57 of them women (ADR 140). Each set's people are
# the same in all its meetings, so a second meeting of a set adds speech but no voice.
SOURCE_MEETINGS = (
    "EN2001a", "EN2002a", "EN2002b", "EN2003a", "EN2004a", "EN2005a", "EN2006a", "EN2009d",
    "ES2002b", "ES2003b", "ES2004b", "ES2005b", "ES2006b", "ES2007c", "ES2008a", "ES2009c",
    "ES2010c", "ES2011b", "ES2012b", "ES2013b", "ES2014b", "ES2015b", "ES2016b",
    "IS1000b", "IS1001b", "IS1002b", "IS1003b", "IS1004b", "IS1005b", "IS1006b", "IS1007c", "IS1008b", "IS1009b",
    "TS3003b", "TS3003c",
)  # fmt: skip

# Every range below is an unmeasured starting value from the spec (#45, #58), judged by listening (ADR 101).
# About 30 clips of about 2 minutes each, the starting size (spec #58, story 38).

# The Typical table (ADR 140): 8 to 10 people and 6 to 8 Phones in a quiet ordinary room, about 10 to 15% of
# speaking time talked over.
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

# Each other Scenario is the Typical table with one hard thing turned up (ADR 140). Where the hard thing needs more
# floor, such as more chairs or other tables, the room grows to hold it and keeps the Typical table's echo.

# About 30 to 40% of speaking time talked over, with quick turns, more short replies inside others' turns, and
# interruptions.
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

# Several people sitting back 1.5 to 3 metres from every Phone, plus a quiet talker.
NO_PHONE_NEARBY = replace(
    TYPICAL_TABLE,
    scenario="No Phone nearby",
    seed=20261131,
    far_people=(3, 4),
    quiet_talkers=(1, 1),
    room_metres=((8.0, 10.0), (6.0, 8.0), (2.5, 3.2)),
)

# A café: other tables chattering, cutlery, laughter and a door.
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

# Short replies of a second or less, such as "yes" or "mm", dealt inside every turn long enough to hold one, so
# crediting is measured where it is weakest. Unlike Talking over each other, nothing else is turned up.
SHORT_REPLIES = replace(
    TYPICAL_TABLE,
    scenario="Short replies",
    seed=20261134,
    backchannel_share=1.0,
)

# Every Scenario the Bench plays, each weighed the same (ADR 140).
SCENARIOS = (
    TYPICAL_TABLE, TALKING_OVER_EACH_OTHER, BIG_TABLE, NO_PHONE_NEARBY, NOISY_ROOM, ECHOEY_ROOM, SHORT_REPLIES
)  # fmt: skip

# The fingerprint of the Test clip set made from SCENARIOS, which every machine plays. Remaking the set records the
# new one here, in the same pull request as the recipes it was made from (ADR 140).
TEST_CLIP_SET = "6ba4805a70386db0cb8164eba6a462176ccb479951f2cb55b8c6495d9827d79a"

# The Source meetings of the Tuning clip set (ADR 140, spec #423): one meeting from each AMI set none of whose people
# is in any Test clip, as each set keeps its people across its meetings. Those are TNO's sets after TS3003 and one
# IDIAP set, holding 40 people, 2 of them women: AMI has no other set whose people the Test clips leave out.
TUNING_SOURCE_MEETINGS = (
    "TS3004b", "TS3005b", "TS3006b", "TS3007b", "TS3008b", "TS3009b", "TS3010b", "TS3011b", "TS3012b", "IB4003",
)  # fmt: skip

# The Tuning clip set's one recipe: a few Typical table clips of the usual length, played only to tune values, never
# to judge a change. Six clips keep its one recording well under $1 and a replay of it to a minute or two.
TUNING_TABLE = replace(
    TYPICAL_TABLE,
    scenario="Typical table for tuning",
    seed=20261203,
    clips=6,
    source_meetings=TUNING_SOURCE_MEETINGS,
)
TUNING_SCENARIOS = (TUNING_TABLE,)

# The fingerprint of the Tuning clip set made from TUNING_SCENARIOS, recorded the same way as TEST_CLIP_SET.
TUNING_CLIP_SET = "3d4ef8a41e0ca4647b57f579e0f35d71457b6f903e4094562dfae1be82e7cfad"


def recipes_of(fingerprint: str) -> tuple[Recipe, ...]:
    """The recipes this code says the set kept under `fingerprint` was made from: TUNING_SCENARIOS for the Tuning clip
    set, and SCENARIOS for any other, a Test clip set, whose check then says whether they match."""
    return TUNING_SCENARIOS if fingerprint == TUNING_CLIP_SET else SCENARIOS
