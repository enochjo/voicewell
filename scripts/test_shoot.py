"""scripts/shoot, drawing the real Phone page in a throwaway checkout."""

import re
import subprocess
import time
from dataclasses import dataclass

import pytest
from throwaway_checkout import throwaway_checkout


@dataclass(frozen=True)
class Shoot:
    """One run of scripts/shoot, and how many seconds it took."""

    ran: subprocess.CompletedProcess[str]
    took: float

    @property
    def said(self) -> str:
        return self.ran.stdout + self.ran.stderr


@pytest.fixture(scope="class")
def shoot(tmp_path_factory: pytest.TempPathFactory) -> Shoot:
    """The Screen "Host at Start" tested where a tap on its main button breaks the page, and where the Screen its Group
    row opens isn't on the list."""
    checkout = throwaway_checkout(tmp_path_factory.mktemp("shoot"))
    checkout.append(
        "phone_page/page/src/page.tsx",
        """
window.addEventListener("click", (event) => {
  if ((event.target as Element).closest(".main-button") !== null) {
    throw new Error("A tap broke the page");
  }
});
""",
    )
    checkout.replace("phone_page/scripted/src/scenes.ts", 'over(hostAtStart, "Groups", "group"),', "")
    started = time.monotonic()
    ran = checkout.run("scripts/shoot", "Host at Start")
    return Shoot(ran, time.monotonic() - started)


class TestAScreenThatFails:
    def test_a_tap_that_breaks_the_page_fails_the_drawing_with_one_error_naming_the_screen_and_tap(
        self, shoot: Shoot
    ) -> None:
        assert shoot.ran.returncode == 1, shoot.said
        assert "1 failed" in shoot.said, shoot.said
        assert re.search(
            r"Host at Start, then tap Start session[^\n]*: the page threw A tap broke the page", shoot.said
        ), shoot.said
        assert "failed" in shoot.ran.stdout.strip().splitlines()[-1], shoot.ran.stdout
        assert shoot.took < 60

    def test_a_tap_landing_on_a_screen_not_on_the_list_fails_the_drawing_naming_the_screen_and_tap(
        self, shoot: Shoot
    ) -> None:
        assert "Host at Start, then tap Group Family: lands on a Screen not on the list" in shoot.said, shoot.said
