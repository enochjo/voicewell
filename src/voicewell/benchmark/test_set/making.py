"""scripts/bench make-clips: makes English's Test set of the 2×2, 5 one-speaker and 5 two-speaker Clips from English Test
meetings, each heard by 2 Phones in the ordinary simulated room, and keeps it on the Home shelf. It rents nothing."""

import json
from pathlib import Path

import numpy as np

from voicewell.benchmark.test_set import KeptTestSets
from voicewell.benchmark.test_set.composing import compose
from voicewell.benchmark.test_set.meetings import in_real_order, read_ami

_LANGUAGE = "eng_Latn"
_SEED = 20261216
_CLIP_SECONDS = 120.0
# Heard by its first Phone alone, which hears all along, a Clip is a whole 1-phone session too.
_PHONES = 2
# Picked by hand from the English Test meetings where each takes the most Turns, each a different person, 3 of the 5
# alone women: each one-speaker Clip is a Speaker's own Turns, each two-speaker Clip two Speakers of one meeting.
_ONE_SPEAKER = (("EN2006a", "FEE087"), ("ES2008a", "FEE032"), ("ES2013b", "FEE051"), ("IS1008b", "MIO086"),
    ("IS1003b", "MIO035"))  # fmt: skip
_TWO_SPEAKERS = (("ES2016b", "FEE064", "MEE061"), ("EN2009d", "FEE083", "FEE096"), ("ES2012b", "MEE045", "MEE048"),
    ("IS1001b", "FIO074", "MIO043"), ("EN2002b", "FEO072", "MEE073"))  # fmt: skip


def make_clips(test_sets: KeptTestSets, sources: Path) -> str:
    """Makes the Test set from the Source meetings in the folder `sources`, keeps it, and says what it made."""
    asked = [(meeting, people) for meeting, *people in (*_ONE_SPEAKER, *_TWO_SPEAKERS)]
    # No Test meeting has ever been learned from.
    test_meetings = json.loads((test_sets.material / _LANGUAGE / "meetings.json").read_text())["test"]
    assert all(meeting in test_meetings for meeting, _ in asked), "every Clip comes from an English Test meeting"
    theirs, speech = read_ami(sources / "ami", tuple(meeting for meeting, _ in asked), _LANGUAGE)
    clips = []
    for number, (meeting, people) in enumerate(asked, start=1):
        name = f"{len(people)}-speaker{'s' * (len(people) != 1)}-{number}"
        seed = int(np.random.SeedSequence([_SEED, number]).generate_state(1)[0])
        plan = in_real_order(np.random.default_rng(seed), theirs, meeting, people, _CLIP_SECONDS)
        clips.append(compose(name, seed, plan, _PHONES, speech))
        print(f"Composed {name} from {meeting}: {len(plan)} Turns.", flush=True)
    holds = (
        f"{len(_ONE_SPEAKER)} one-speaker and {len(_TWO_SPEAKERS)} two-speaker Clips, each heard by {_PHONES} Phones"
    )
    fingerprint = test_sets.keep(_LANGUAGE, clips, holds)
    return (
        f"Kept English's Test set {fingerprint}, {holds}, and named it in the Benchmark's material. Hear it next with "
        f"scripts/bench make-stored-model-outputs {_LANGUAGE}."
    )
