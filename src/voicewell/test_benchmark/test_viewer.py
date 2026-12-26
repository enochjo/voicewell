import json
from pathlib import Path

import pytest

from voicewell.benchmark.machine import Stopped
from voicewell.test_benchmark.owner import CLAUSES, MEETING, PLAIN, SPLIT, TO_KOREAN, Line, heard, talking


class TestTheViewer:
    def test_it_shows_what_was_said_what_the_phones_showed_and_each_error_where_it_happened(
        self, tmp_path: Path
    ) -> None:
        owner = heard(tmp_path, MEETING, PLAIN)
        run = owner.run("diarization")

        viewed = json.loads(owner.viewed(run))
        clips = {clip["name"]: clip for clip in viewed["this_run"]["clips"]}
        assert list(clips) == ["meeting, 1 phone", "plain, 1 phone", "meeting, 2 phones", "plain, 2 phones"]
        found = [
            (each["place"], each["error"], each["at"], *map(words_alone, (each["said"], each["this_run"])))
            for each in viewed["errors"]
        ]
        shown_wrong = ("substitution", 6.0, "honey", "hazel")
        missed = ("deletion", 8.5, "iris jam kiwi lemon", "")
        taken_for_ann = ("speaker_confusion", 24.5, "nut olive peach quince", "nut olive peach quince")
        alone, both = "meeting, 1 phone", "meeting, 2 phones"
        assert found == [
            (alone, *shown_wrong),
            (both, *shown_wrong),
            (alone, *missed),
            (alone, *taken_for_ann),
            (both, *taken_for_ann),
        ]

        meeting = clips["meeting, 2 phones"]
        assert [turn["words"][0]["text"] for turn in meeting["reference"]] == ["apple", "elder", "iris", "rice", "nut"]
        for phone, (_, recording) in zip(meeting["phones"], MEETING.clip.phones, strict=True):
            bubbles: dict[int, str] = {}
            for told in (each["message"] for each in phone["received"] if each["message"]["kind"] == "bubble"):
                bubbles[told["id"]] = " ".join(told["final"])
            assert "elder figs grape hazel" in bubbles.values()
            assert owner.views(run)(f"/recordings/meeting, 2 phones/{phone['name']}") == recording
        saved = [moment for moment in meeting["moments"] if moment["lane"] == "Lines"]
        vine_wheat_ends_at = 35.5
        assert any("vine wheat" in moment["explanation"] and moment["at"] > vine_wheat_ends_at for moment in saved)

    def test_errors_come_in_the_order_they_show_though_their_words_were_said_in_another(self, tmp_path: Path) -> None:
        shown_late = Line("ann", 0.5, "apple banana cherry, dates elder figs grape")
        misheard = Line("bob", 9.0, "quince rice, salt tea umber.", heard="quince rice, salt sea umber.")
        owner = heard(tmp_path, talking("late", shown_late, misheard))
        run = owner.run(*TO_KOREAN, owner.config(bubble_pause_seconds="8.0"))

        errors = [each for each in json.loads(owner.viewed(run))["errors"] if each["place"] == "late, 2 phones"]
        assert [words_alone(each["said"]) for each in errors if each["error"] != "slow"] == [
            "apple banana cherry,",
            "tea",
            "dates elder figs grape",
            "quince rice,",
            "salt sea umber.",
        ]

    def test_each_error_listed_is_in_a_clip_the_run_played_so_it_opens(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, MEETING, PLAIN, SPLIT)
        assert "voice_split" in {each["error"] for each in json.loads(owner.viewed(owner.run("diarization")))["errors"]}
        owner.keeps_test_set([MEETING, PLAIN])

        viewed = json.loads(owner.viewed(owner.run("diarization")))

        assert {each["place"] for each in viewed["errors"]} == {"meeting, 1 phone", "meeting, 2 phones"}

    def test_a_run_is_shown_though_the_last_was_kept_by_an_older_viewer(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, CLAUSES)
        old, new = owner.run(*TO_KOREAN), owner.run(*TO_KOREAN)
        (old.folder / "viewer.json").write_text('{"clips": [{"title": "clauses"}]}')

        viewed = json.loads(owner.viewed(new))

        assert viewed["last_run"] is None
        assert [clip["name"] for clip in viewed["this_run"]["clips"]] == ["clauses, 1 phone", "clauses, 2 phones"]
        with pytest.raises(Stopped):
            owner.viewed(old)


def words_alone(said: str) -> str:
    return said.rpartition(": ")[2]
