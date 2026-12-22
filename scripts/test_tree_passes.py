"""Passes kept by tree, as scripts/test and scripts/shoot keep them, in a throwaway checkout whose Tests are quick."""

import json
from pathlib import Path

from throwaway_checkout import ThrowawayCheckout, throwaway_checkout


def with_a_quick_seam(folder: Path) -> ThrowawayCheckout:
    """A clean checkout whose Tests are one passing test."""
    checkout = throwaway_checkout(folder)
    checkout.write("scripts/test_quick.py", "def test_passes() -> None:\n    pass\n")
    checkout.keep_only_seams("scripts/test_quick.py")
    checkout.commit("One quick seam")
    return checkout


def with_a_quick_drawing(folder: Path) -> ThrowawayCheckout:
    """A clean checkout whose Tests are a drawing test that at once writes a stand-in Drawing: one Shot, holding the
    tree drawn, and an index naming that tree and whether Screens were named."""
    checkout = throwaway_checkout(folder)
    checkout.write(
        "phone_page/page.drawn.test.ts",
        'import { execFileSync } from "node:child_process";\n'
        'import { mkdirSync, rmSync, writeFileSync } from "node:fs";\n'
        'import { test } from "vitest";\n\n'
        'test("draws", () => {\n'
        '  const tree = execFileSync("git", ["rev-parse", "HEAD^{tree}"], { encoding: "utf8" }).trim();\n'
        '  const partial = (process.env.VOICEWELL_DRAWING_SCREENS ?? "").trim() !== "";\n'
        '  rmSync("phone_page/shots", { recursive: true, force: true });\n'
        '  mkdirSync("phone_page/shots", { recursive: true });\n'
        '  writeFileSync("phone_page/shots/a-shot.png", tree);\n'
        '  writeFileSync("phone_page/shots/index.json", JSON.stringify({ tree, partial, files: [] }));\n'
        "});\n",
    )
    checkout.keep_only_seams("phone_page/page.drawn.test.ts")
    checkout.commit("A quick drawing")
    return checkout


class TestAPassStandsOnlyForItsTree:
    def test_a_tree_with_any_file_changed_even_a_lock_file_runs_everything_again(self, tmp_path: Path) -> None:
        checkout = with_a_quick_seam(tmp_path)
        assert checkout.run("scripts/test").returncode == 0
        assert "The Tests already passed on this tree" in checkout.run("scripts/test").stdout
        checkout.append("package-lock.json", "\n")
        checkout.commit("The lock file, changed")

        ran = checkout.run("scripts/test")

        assert ran.returncode == 0, ran.stdout + ran.stderr
        assert "already passed" not in ran.stdout
        assert "passed  scripts/test_quick.py" in ran.stdout

    def test_a_checkout_with_uncommitted_changes_runs_in_full_and_records_no_pass(self, tmp_path: Path) -> None:
        checkout = with_a_quick_seam(tmp_path)
        checkout.write("notes.txt", "Not committed.\n")
        assert checkout.run("scripts/test").returncode == 0

        again = checkout.run("scripts/test")
        (checkout.path / "notes.txt").unlink()
        once_clean = checkout.run("scripts/test")

        for ran in (again, once_clean):
            assert ran.returncode == 0, ran.stdout + ran.stderr
            assert "already passed" not in ran.stdout
            assert "passed  scripts/test_quick.py" in ran.stdout

    def test_a_run_of_only_some_seams_screens_or_checks_records_no_pass(self, tmp_path: Path) -> None:
        checkout = with_a_quick_drawing(tmp_path)
        for some in (
            ("scripts/test", "phone_page/page.drawn.test.ts"),
            ("scripts/shoot", "Host at Start"),
            ("scripts/check", "hang-stop"),
        ):
            assert checkout.run(*some).returncode == 0, some

        assert not (checkout.path / ".git/voicewell-passes").exists()


class TestTheDrawingKeptWithAPass:
    def test_a_cached_pass_in_any_worktree_replaces_stale_pictures_with_that_trees_drawing(
        self, tmp_path: Path
    ) -> None:
        checkout = with_a_quick_drawing(tmp_path)
        tree = checkout.git("rev-parse", "HEAD^{tree}")
        assert checkout.run("scripts/test").returncode == 0
        other = checkout.worktree("other")
        other.write("phone_page/shots/stale.png", "drawn from other code")

        for command, what in (("scripts/test", "The Tests"), ("scripts/shoot", "The Drawing")):
            ran = other.run(command)

            assert ran.returncode == 0, ran.stdout + ran.stderr
            assert f"{what} already passed on this tree" in ran.stdout
            shots = other.path / "phone_page/shots"
            assert sorted(path.name for path in shots.iterdir()) == ["a-shot.png", "index.json"]
            assert (shots / "a-shot.png").read_text() == tree
            assert json.loads((shots / "index.json").read_text())["tree"] == tree
