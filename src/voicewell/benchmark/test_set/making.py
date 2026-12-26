import json
from pathlib import Path

import numpy as np

from voicewell.benchmark.said import counted
from voicewell.benchmark.test_set import KeptTestSets
from voicewell.benchmark.test_set.meetings import in_real_order, read_ami

SOURCE_LANGUAGE = "eng_Latn"
_SEED = 20261216
_CLIP_SECONDS = 120.0
_PHONES = 2
_ONE_SPEAKER = (
    ("EN2006a", "FEE087"),
    ("ES2008a", "FEE032"),
    ("ES2013b", "FEE051"),
    ("IS1008b", "MIO086"),
    ("IS1003b", "MIO035"),
)
_TWO_SPEAKERS = (
    ("ES2016b", "FEE064", "MEE061"),
    ("EN2009d", "FEE083", "FEE096"),
    ("ES2012b", "MEE045", "MEE048"),
    ("IS1001b", "FIO074", "MIO043"),
    ("EN2002b", "FEO072", "MEE073"),
)


def make_clips(test_sets: KeptTestSets, sources: Path) -> str:
    from voicewell.benchmark.test_set.composing import compose

    asked = [(meeting, people) for meeting, *people in (*_ONE_SPEAKER, *_TWO_SPEAKERS)]
    test_meetings = json.loads((test_sets.material / SOURCE_LANGUAGE / "meetings.json").read_text())["test"]
    assert all(meeting in test_meetings for meeting, _ in asked), "every Clip comes from an English Test meeting"
    ami = read_ami(sources / "ami", tuple(meeting for meeting, _ in asked), SOURCE_LANGUAGE)
    clips = []
    for number, (meeting, people) in enumerate(asked, start=1):
        name = f"{counted(len(people), 'speaker').replace(' ', '-')}-{number}"
        seed = int(np.random.SeedSequence([_SEED, number]).generate_state(1)[0])
        plan = in_real_order(
            np.random.default_rng(seed), ami.stretches, meeting=meeting, people=people, clip_seconds=_CLIP_SECONDS
        )
        clips.append(compose(name, seed, plan, phones=_PHONES, speech=ami.speech))
        print(f"Composed {name} from {meeting}: {len(plan)} Turns.", flush=True)
    holds = (
        f"{len(_ONE_SPEAKER)} one-speaker and {len(_TWO_SPEAKERS)} two-speaker Clips, each heard by {_PHONES} Phones"
    )
    fingerprint = test_sets.keep(SOURCE_LANGUAGE, clips, holds=holds)
    return (
        f"Kept English's Test set {fingerprint}, {holds}, and named it in the Benchmark's material. Hear it next with "
        f"scripts/bench make-stored-model-outputs {SOURCE_LANGUAGE}."
    )
