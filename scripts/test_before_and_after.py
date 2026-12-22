"""scripts/before-and-after, comparing two commits of the real Phone page in a throwaway checkout, its list of Screens cut
to a few."""

import json
import sys
from pathlib import Path

import pytest
from throwaway_checkout import ThrowawayCheckout, throwaway_checkout

SCENES = "phone_page/scripted/src/scenes.ts"


def _listing(checkout: ThrowawayCheckout, was: str, *screens: str) -> str:
    """Cuts the list of Screens to these, where it was cut to `was`; gives the cut."""
    cut = f"scenes.filter(({{ name }}) => {json.dumps(screens)}.includes(name)).map((each) =>"
    checkout.replace(SCENES, was, cut)
    return cut


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS itself makes Before-and-after clips")
class TestBeforeAndAfter:
    def test_every_changed_screen_gets_a_clip_saying_what_changed_and_an_unchanged_one_none(
        self, tmp_path: Path
    ) -> None:
        checkout = throwaway_checkout(tmp_path)
        kept = ("Host at Start", "Host at Start, Groups", "Ended, with Receipt")
        cut = _listing(checkout, "scenes.map((each) =>", *kept, "Host at Start, Receipts")
        checkout.commit("Before")
        _listing(checkout, cut, *kept, "Host, session lost")
        # A pop-up closes at another pace, which nothing standing still shows.
        checkout.replace("phone_page/page/src/pop_up.tsx", 'eases: "snappy"', 'eases: "steady"')
        # An ended session's words spread out at the largest text only.
        checkout.append("phone_page/page/src/page.css", "\nmain.ended { letter-spacing: max(0px, 1rem - 20px); }\n")

        ran = checkout.run("scripts/before-and-after", "HEAD")

        assert ran.returncode == 0, ran.stdout + ran.stderr
        folder = checkout.path / "phone_page/before-and-after"
        changed = {each["screen"]: each for each in json.loads((folder / "index.json").read_text())}
        assert {name: each["missing"] for name, each in changed.items()} == {
            "Host at Start, Groups": None,
            "Ended, with Receipt": None,
            "Host, session lost": "before",
            "Host at Start, Receipts": "after",
        }
        # Choosing a Group closes the pop-up the same way, so it is shown once.
        assert changed["Host at Start, Groups"]["motions"] == ["tap Close"]
        assert [still["view"] for still in changed["Ended, with Receipt"]["stills"]] == [
            "largest text",
            "largest text, toolbar collapsed",
        ]
        for each in changed.values():
            assert (folder / each["beforeAndAfterClip"]).stat().st_size > 10_000, each
