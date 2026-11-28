"""The Scenarios the Bench plays, by their recipes, and the Test clip set made from them (ADRs 22, 63)."""

from voicewell.bench.test_clip_set import Recipe

# The Typical table (ADR 63): 8 to 10 people and 6 to 8 Phones in a quiet ordinary room, about 10 to 15% of
# speaking time talked over (spec #58). A few clips for now; the full size comes with issue #81.
TYPICAL_TABLE = Recipe(
    scenario="Typical table",
    seed=20261128,
    clips=4,
    clip_seconds=120.0,
    # The ten Source meetings on the Mac (docs/research/test-clips-and-ami-transcripts.md).
    source_meetings=(
        "EN2002a",
        "EN2002b",
        "EN2002c",
        "ES2002b",
        "ES2008a",
        "IS1001b",
        "IS1003b",
        "IS1009b",
        "TS3003b",
        "TS3003c",
    ),  # fmt: skip
    people=(8, 10),
    phones=(6, 8),
    overlap_share=(0.10, 0.15),
    backchannel_share=0.3,
    room_metres=((5.0, 8.0), (4.0, 6.0), (2.5, 3.2)),
    reverberation_seconds=(0.3, 0.5),
    talker_level_db=(-4.0, 4.0),
    room_noise_db=(-45.0, -35.0),
    phone_sensitivity_db=(-3.0, 3.0),
    phone_hiss_dbfs=(-75.0, -65.0),
    phone_offset_seconds=(-0.08, 0.21),
    phone_drift_ppm=(-100.0, 100.0),
    late_phones_share=0.5,
    late_phones=(1, 3),
    late_by_clip_share=(0.05, 0.5),
    gap_share=0.3,
    gap_seconds=(0.5, 3.0),
)

# Every Scenario the Bench plays, each weighed the same (ADR 63).
SCENARIOS = (TYPICAL_TABLE,)

# The fingerprint of the Test clip set made from SCENARIOS, which every machine plays. Remaking the set records the
# new one here, in the same pull request as the recipes it was made from (ADR 22).
TEST_CLIP_SET = "e1535ddd4b51a1e13f06633e4f52b164087a225748d5791446a51f0b838c4670"
