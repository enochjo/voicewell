"""Remaking stale Recorded hearings on a GPU rented from RunPod (ADR 141, spec #433): the Mac's end, which hands one
rented GPU the code being played and the Test clips to hear; and a GPU's end, which hears them."""

import asyncio
import json
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from voicewell.bench.one_gpu import OneGpu, Receipt
from voicewell.bench.run_record import Stopped
from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.replaying.hearings_shelf import HeardOn, HearingsShelf
from voicewell.bench.replaying.test_clip_set import Recipe, TestClip, TestClipSet, open_test_clip_set
from voicewell.hearing import Listener, RecordedHearing, RecordingListener, heard_with
from voicewell.renting import Card


# What a GPU is told to remake, sent beside the code.
REMAKE_ORDER = "remake-order.json"
# The GPU's command, run from a folder holding the code as it is laid out in the checkout.
COMMAND = "bash src/voicewell/bench/on_a_rented_gpu.sh"


@dataclass(frozen=True)
class Order:
    """What a remake is asked for: the Recorded hearings of `test_clips`, heard by `code`, each file at its path in
    the checkout."""

    code: Mapping[str, bytes]
    test_clips: list[TestClip]


@dataclass(frozen=True)
class Remade:
    """A remake whose GPU's work didn't fail: its GPU's `receipt`; the names of the Test clips whose Recorded hearings
    it `brought_home`, every one when the GPU's work ended well, none known when its hour ran out first, though the GPU
    kept each it heard before; and whether its hour `ran_out`. It says what it remade, and what came of it, itself, in
    plain English."""

    receipt: Receipt
    brought_home: frozenset[str]
    ran_out: bool

    def remade_the_recorded_hearings_of(self, test_clips: str) -> str:
        """That it remade the Recorded hearings of `test_clips`, as "1 of 1 Test clips missing", and what it rented
        and cost, as its receipt says it."""
        return f"Remade the Recorded hearings of {test_clips}. {self.receipt.said()}"

    def yet_wont_replay(self, whys: str) -> str:
        """That Recorded hearings it brought home still won't replay on this machine, `whys` saying why, with what it
        rented and cost and where its GPU's logs are."""
        return (
            f"Recorded hearings just remade on a rented GPU still won't replay on this machine: {whys}. "
            f"{self.receipt.said()} {self.receipt.where_logs_are()}"
        )

    def didnt_reach(self, test_clip: str) -> str:
        """That its GPU's hour ran out before it reached the Test clip named `test_clip`, which the next remake of
        missing hearings remakes, without a full stop."""
        return (
            f"{test_clip} wasn't reached before the GPU's hour ran out; run scripts/bench remake-hearings again to "
            "carry on"
        )


class Remaking:
    """Remakes Recorded hearings on one GPU at a time from `gpu`. The GPU is given the code being played, and its
    renting's secrets: the keys its command needs, to the Bench's folder on the Home shelf and the models' downloads
    (ADR 130)."""

    def __init__(self, gpu: OneGpu) -> None:
        self._gpu = gpu

    def remake(self, test_clip_set: TestClipSet, order: Order, logs: Path) -> Remade | Stopped:
        """Remakes the Recorded hearing of each Test clip `order` names, of `test_clip_set`, whole, every Phone in it
        (ADR 120), heard by the code it gives, on one GPU rented, run and ended as `OneGpu.run` promises, its logs kept
        in the folder `logs`, `gpu.log` holding what it printed, its App log entries among it (ADR 120). The GPU keeps
        each clip's hearing on the Home shelf as soon as it is heard, so the clips finished stay kept however the remake
        ends. Answers what it brought home and the GPU's receipt.

        Stopped, saying why, when nothing was rented, as `OneGpu.run` says; or when the GPU's work failed, with what it
        printed last, what it rented and cost, and where its logs are. Stopped by Ctrl-C, or the terminate or hang-up
        signal, it raises KeyboardInterrupt, as `OneGpu.run` does."""
        worked = self._gpu.run(
            lambda card: {**order.code, REMAKE_ORDER: _order(test_clip_set, order.test_clips, card)},
            COMMAND,
            logs,
        )
        if isinstance(worked, Stopped):
            return worked
        ran, receipt = worked.ran, worked.receipt
        if ran is not None and ran.exit_code != 0:
            return Stopped(
                f"The GPU failed; what it printed last:\n{ran.output[-4000:]}\n{receipt.said()} "
                f"{receipt.where_logs_are()}"
            )
        brought_home = frozenset(clip.name for clip in order.test_clips) if ran is not None else frozenset[str]()
        return Remade(receipt, brought_home, ran_out=ran is None)


def hear_on_this_gpu(
    sent: Path,
    recipes_of: Callable[[str], Sequence[Recipe]],
    shelf: HomeShelf,
    listener_for: Callable[[TestClip], Listener],
) -> None:
    """The GPU's end of a remake, run from the folder `sent` holding what a Remaking sent: opens the set its order
    names against the recipes `recipes_of` gives for its fingerprint, from `shelf` into `sent`'s `test-clip-sets`,
    fetching only the Test clips it names, and plays each through a session that hears it through its own Listener from
    `listener_for`, given the clip, keeping what was heard as the clip's Recorded hearing on the Hearings shelf of
    `shelf` as soon as the clip is heard, one clip at a time, with the Card it names, at the price it gives, as
    `HearingsShelf.keep` keeps it."""
    asked = json.loads((sent / REMAKE_ORDER).read_bytes())
    local_copies = sent / "test-clip-sets"
    local_copies.mkdir(exist_ok=True)
    opened = open_test_clip_set(recipes_of(asked["test_clip_set"]), asked["test_clip_set"], shelf, local_copies)
    # The Mac opened this very set from the Home shelf, with this very code, before renting.
    assert not isinstance(opened, Stopped), opened
    card = Card.read(asked)
    hearings = HearingsShelf(shelf)
    clips = list(opened.test_clips_named(asked["test_clips"]))
    while clips:
        # Each clip is let go of once kept, as its Phones keep the audio they read to be heard, 11.5 MB a Phone of a
        # 2-minute clip, rather than hold every clip's at once.
        clip = clips.pop(0)
        recording = RecordingListener(listener_for(clip))
        asyncio.run(clip.play(recording))
        hearings.keep(
            RecordedHearing(heard_with(recording.builds), clip.audio, recording.kept()),
            HeardOn(card),
        )


def on_a_rented_gpu(
    scenarios: Sequence[Recipe],
    shelf: HomeShelf,
    listener_for: Callable[[TestClip], Listener],
) -> Callable[[Mapping[str, bytes], Mapping[str, str]], str | None]:
    """The GPU end of every job the Bench sends a GPU it rents, for a GPU stood in for in this process (ADR 150): given
    the files a job sent, each by its path, and its secrets, it runs the job as the GPU's command would and answers
    what it printed. A remake's is heard as `hear_on_this_gpu` hears it, from a folder of its own holding the remake's
    order, against `scenarios`, keeping each Recorded hearing on `shelf`, each Test clip heard by its own Listener from
    `listener_for`, as the code would hear it."""

    def run(sent: Mapping[str, bytes], _secrets: Mapping[str, str]) -> str | None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / REMAKE_ORDER).write_bytes(sent[REMAKE_ORDER])
            hear_on_this_gpu(Path(folder), lambda _set: scenarios, shelf, listener_for)
        return None

    return run


def _order(test_clip_set: TestClipSet, test_clips: Sequence[TestClip], card: Card) -> bytes:
    """What a GPU on `card` is told to remake: `test_clips`, of `test_clip_set`."""
    return json.dumps(
        {
            "test_clip_set": test_clip_set.fingerprint,
            "test_clips": [clip.name for clip in test_clips],
            **card.written(),
        }
    ).encode()
