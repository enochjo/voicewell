import asyncio
import json
import multiprocessing
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import pytest
from checkout import ROOT

from voicewell.benchmark.command import bench
from voicewell.benchmark.machine import Stopped
from voicewell.session.bubbles.translator.fake import FakeTranslator
from voicewell.shared.clock.stepped import SteppedClock
from voicewell.test_benchmark.owner import CLAUSES, MEETING, PLAIN, SPLIT, TO_KOREAN, Owner, heard, silent

TO_JAPANESE = ("translation", "eng_Latn→jpn_Jpan")

_BOTH_CONDITIONS: Sequence[str] = ["2 speakers heard by 1 phone", "2 speakers heard by 2 phones"]

_ONE_RUN = """
import sys
from pathlib import Path
from voicewell.test_benchmark.owner import CLAUSES, TO_KOREAN, heard

if __name__ == "__main__":
    heard(Path(sys.argv[1]), CLAUSES).run(*TO_KOREAN)
"""


class TestTheFigures:
    def test_who_said_what_is_scored_as_worked_out_by_hand(self, tmp_path: Path) -> None:
        run = heard(tmp_path, MEETING, PLAIN, SPLIT).run("diarization")

        alone, both = (run.conditions[f"2 speakers heard by {phones}"] for phones in ("1 phone", "2 phones"))
        meeting_alone, meeting = (condition.clips[0] for condition in (alone, both))
        assert (meeting["Word error rate"], meeting_alone["Word error rate"]) == (11 / 20, 15 / 20)
        assert (meeting["Deletions"], meeting_alone["Deletions"]) == (0, 4 / 20)
        assert (meeting["Insertions"], meeting_alone["Insertions"]) == (2 / 20, 2 / 20)
        assert (meeting["Coverage"], meeting_alone["Coverage"]) == (8 / 10, 6 / 10)
        assert (meeting["Purity"], meeting_alone["Purity"]) == pytest.approx((8 / 11, 6 / 9), abs=1e-4)
        assert both.figures["Word error rate"] == {"pooled": pytest.approx(11 / 30, abs=1e-4)}
        assert both.figures["Coverage"] == {"median": 0.9, "minimum": 0.8}
        assert both.figures["Speaker count error"] == {"speakers": 2, "voices_median": 2, "voices_farthest": 2}

        split = run.conditions["1 speaker heard by 2 phones"].figures
        assert split["Speaker count error"] == {"speakers": 1, "voices_median": 2, "voices_farthest": 2}
        assert split["Coverage"]["minimum"] == pytest.approx(8 / 12, abs=1e-4)
        assert "Purity" not in split

    def test_translations_are_scored_by_what_the_reader_waited_for_and_read(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, CLAUSES)
        run = owner.run(*TO_KOREAN)

        condition = run.conditions["2 speakers heard by 2 phones"].figures
        viewed = json.loads(owner.viewed(run))
        assert condition["Latency"] == {"median": pytest.approx(4.1, abs=0.05), "worst": pytest.approx(4.6, abs=0.05)}
        assert condition["Normalized erasure"] == {"median": 0, "worst": 0}
        assert condition["Quality estimate"] == {"median": 3.04, "worst": 4.05}
        worst = viewed["worst_estimated"][1]["clauses"]
        assert [each["said"] for each in worst][::3] == ["dates elder figs grape", "quince rice,"]


class TestPayingOnce:
    def test_haiku_is_asked_only_what_no_run_asked_before(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, CLAUSES)
        patient = owner.config(bubble_pause_seconds="4.5")
        another_model = owner.config(model='"another-haiku"')
        for played in ((), (patient,), (another_model,), ()):
            owner.run(*TO_KOREAN, *played)

        asked = [len(haiku.requests) for haiku in owner.haiku]
        assert asked[0] > 0
        assert asked == [asked[0], 0, asked[0], 0]
        assert sorted(said for said, _ in owner.estimator.estimated) == [
            "apple banana cherry,",
            "dates elder figs grape",
            "quince rice,",
            "salt sea umber.",
        ]

    def test_a_run_plays_beside_the_empty_folder_a_deleted_module_leaves(self, tmp_path: Path) -> None:
        shutil.copytree(ROOT / "src", tmp_path / "src", ignore=shutil.ignore_patterns("__pycache__"))
        for file in ("pyproject.toml", "uv.lock"):
            shutil.copy2(ROOT / file, tmp_path)
        (tmp_path / "src/voicewell/session/watcher/__pycache__").mkdir(parents=True)
        script = tmp_path / "one_run.py"
        script.write_text(_ONE_RUN)

        settings = {**os.environ, "PYTHONPATH": str(tmp_path / "src")}
        command = [sys.executable, str(script), str(tmp_path / "owner")]
        ran = subprocess.run(command, env=settings, capture_output=True, text=True, check=False)
        assert ran.returncode == 0, ran.stderr

    def test_a_clip_is_heard_on_a_gpu_once_and_none_is_rented_once_every_clip_is(self, tmp_path: Path) -> None:
        owner = Owner(tmp_path, [PLAIN])
        with pytest.raises(Stopped, match="plain"):
            bench(["diarization"], owner.outside)
        (first,) = owner.rents()
        owner.runs_on(first)

        assert owner.rents() == []
        owner.keeps_test_set([PLAIN, SPLIT])
        (second,) = owner.rents()
        assert owner.runs_on(second) == ["split"]
        assert owner.rents() == []

    def test_what_gpus_heard_before_is_still_found(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, silent("one-second", 1))

        kept = {name.rpartition("/")[0] for name in owner.shelf.files if name.startswith("stored-model-outputs/")}
        audio = "38e593d8f592305bdac92f3ef4eebae7c727e18bbe3479f2ab8afed706aaad61"
        way = "a4613ed98bd8a7d54d39e03c46c498e55c6a1c409315aae7e1b5dcf81daadf9f"
        assert kept == {f"stored-model-outputs/eng_Latn/{audio}/{way}"}


class TestAStoppedRun:
    def test_a_run_that_stops_keeps_nothing_but_what_was_paid_for(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, CLAUSES)
        whole = owner.run(*TO_KOREAN, owner.config(model='"another-haiku"'))
        owner.estimator.stops_at_batch = 0
        owner.estimator.model = "another estimator"
        with pytest.raises(Stopped):
            bench(TO_KOREAN, owner.outside)

        assert owner.runs() == {whole.folder.name}
        owner.estimator.stops_at_batch = None
        after = owner.run(*TO_KOREAN)
        assert after.last_run == whole.folder.name
        assert [len(haiku.requests) > 0 for haiku in owner.haiku] == [True, True, False]

    def test_judging_says_how_far_it_is_and_a_run_stopped_midway_goes_on_from_there(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        def judged() -> list[tuple[str, str]]:
            return re.findall(r"^Judged (\d+) of (\d+) ", capsys.readouterr().out, re.MULTILINE)

        owner = heard(tmp_path, CLAUSES)
        owner.estimator.stops_at_batch = 1
        with pytest.raises(Stopped):
            bench(TO_KOREAN, owner.outside)
        assert judged() == [("0", "4"), ("3", "4")]

        owner.estimator.stops_at_batch = None
        owner.run(*TO_KOREAN)
        assert judged() == [("0", "1"), ("1", "1")]
        assert len(owner.estimator.estimated) == len(set(owner.estimator.estimated))

        owner.run(*TO_KOREAN)
        assert judged() == []

    def test_a_run_killed_part_way_is_never_the_last_run_nor_shown(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, CLAUSES)
        whole, killed = owner.run(*TO_KOREAN), owner.run(*TO_KOREAN)
        (killed.folder / "comparison.json").unlink()

        assert owner.run(*TO_KOREAN).last_run == whole.folder.name
        with pytest.raises(Stopped):
            owner.viewed(killed)

    def test_a_player_killed_for_want_of_memory_stops_the_run_rather_than_leaving_it_waiting(
        self, tmp_path: Path
    ) -> None:
        owner = heard(tmp_path, CLAUSES)

        async def once_every_player_is_killed() -> None:
            for player in multiprocessing.active_children():
                player.kill()
            await asyncio.Event().wait()

        haiku = FakeTranslator(SteppedClock(), 0)
        haiku.answers_after(once_every_player_is_killed)
        owner.outside = replace(owner.outside, translator=lambda _entries: haiku)
        with pytest.raises(RuntimeError, match="clauses"):
            bench(TO_KOREAN, owner.outside)

        assert owner.runs() == set()

    def test_a_run_plays_to_its_end_though_haiku_answers_after_it_was_given_up(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, CLAUSES, PLAIN)

        asks: list[asyncio.Event] = []

        async def once_asked_again() -> None:
            if asks:
                asks[-1].set()
            asks.append(asyncio.Event())
            await asks[-1].wait()

        haiku = FakeTranslator(SteppedClock(), 0)
        haiku.answers_after(once_asked_again)
        owner.outside = replace(owner.outside, translator=lambda _entries: haiku)
        gives_up = owner.config(time_limit_seconds="1.0", players="1", clips_a_player_plays_at_once="1")

        run = owner.run(*TO_KOREAN, gives_up)

        assert run.conditions["2 speakers heard by 2 phones"].figures["Latency"] == {"median": None, "worst": None}


class TestComparing:
    def test_a_run_is_compared_with_the_last_of_the_same_direction_figure_by_figure(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, CLAUSES)
        patient = owner.config(bubble_pause_seconds="7.0")
        first = owner.run(*TO_KOREAN)
        slower = owner.run(*TO_KOREAN, patient)
        same = owner.run(*TO_KOREAN, patient)
        japanese = owner.run(*TO_JAPANESE)
        quicker = owner.run(*TO_KOREAN)

        assert first.last_run is japanese.last_run is None
        for run, last in ((slower, first), (same, slower), (quicker, same)):
            assert run.last_run == last.folder.name
        nothing_moved, moved = json.loads(same.comparison), json.loads(slower.comparison)["conditions"]
        assert nothing_moved["conditions"] == nothing_moved["clips"] == []
        assert [condition["condition"] for condition in moved] == _BOTH_CONDITIONS
        for condition in moved:
            was, now = (run.conditions[condition["condition"]].figures["Latency"]["worst"] for run in (first, slower))
            assert condition["moved"]["Latency.worst"] == {"last_run": was, "this_run": now}
            assert not any(figure.startswith("Quality estimate") for figure in condition["moved"])

        for run, wrong, slow in (
            (first, "found", None),
            (slower, "still there", "new"),
            (same, "still there", "still there"),
            (quicker, "still there", "fixed"),
        ):
            viewed = json.loads(owner.viewed(run))
            errors = {each["error"]: each["status"] for each in viewed["errors"]}
            assert (errors["substitution"], errors.get("slow")) == (wrong, slow)

    def test_a_figure_that_can_no_longer_be_worked_out_is_shown_as_moved(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, CLAUSES)
        owner.run(*TO_KOREAN)
        silent_haiku = FakeTranslator(SteppedClock(), 0, model="another-haiku")
        silent_haiku.fails = True
        owner.outside = replace(owner.outside, translator=lambda _entries: silent_haiku)

        untranslated = json.loads(owner.run(*TO_KOREAN).comparison)

        for clip in untranslated["clips"]:
            assert clip["moved"]["Normalized erasure"] == {"last_run": 0, "this_run": None}
        assert [clip["condition"] for clip in untranslated["clips"]] == _BOTH_CONDITIONS
