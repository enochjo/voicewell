"""scripts/check, run in a throwaway checkout: that no Static check passes what it is there to fail."""

import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from throwaway_checkout import ThrowawayCheckout, throwaway_checkout


def the_front_desk_needs_torch(checkout: ThrowawayCheckout) -> None:
    checkout.replace("pyproject.toml", "front-desk = [\n", 'front-desk = [\n    "torch==2.8.0",\n')
    locked = checkout.run("uv", "lock", "--offline", "--quiet")
    assert locked.returncode == 0, locked.stderr


def python_reaches_past_interfaces(checkout: ThrowawayCheckout) -> None:
    checkout.write("src/voicewell/clock/runs_a_command.py", "import subprocess\n\nRUN = subprocess.run\n")
    checkout.write(
        "src/voicewell/test_reaching.py",
        "from voicewell.phone_link.messages import __name__ as inside\n\n\n"
        "def test_reaches_inside_the_phone_link() -> None:\n    assert inside\n",
    )


def javascript_reaches_past_interfaces(checkout: ThrowawayCheckout) -> None:
    checkout.write(
        "phone_page/page/src/waits_on_the_browser.ts",
        "export const later = (then: () => void): number => setTimeout(then);\n",
    )
    checkout.write("phone_page/page/src/drives_a_browser.ts", 'export { webkit } from "playwright";\n')
    checkout.write(
        "phone_page/reaching.test.ts",
        'import { expect, test } from "vitest";\n'
        'import { realWorld } from "./page/src/real_world";\n\n'
        'test("reaches inside the Page", () => {\n  expect(realWorld).toBeDefined();\n});\n',
    )


def the_page_uses_what_ships_without_it(checkout: ThrowawayCheckout) -> None:
    checkout.write("phone_page/page/src/mistyped.ts", 'export const one: number = "one";\n')
    checkout.write("phone_page/page/src/uses_the_try_page.ts", 'export { SCENES } from "../../scripted/src/scenes";\n')
    checkout.write("phone_page/page/src/uses_the_harness.ts", 'export { SCREENS } from "../../harness/src/harness";\n')


def comments_say_too_much(checkout: ThrowawayCheckout) -> None:
    checkout.write(
        "scripts/says_too_much.py",
        'def one() -> int:\n    """Gives one.\n    Then says how,\n    at length."""\n    return 1\n',
    )
    checkout.write(
        "phone_page/page/src/says_too_much.ts",
        "/** Gives one.\n * Then says how,\n * at length. */\n"
        "export function one(): number {\n"
        "  // Why,\n  // and why again,\n  // and once more.\n"
        "  return 1;\n"
        "}\n",
    )


# Each Static check's deliberate breach, by the check's id, with words its failure must hold, which name the breach.
BREACHES: dict[str, tuple[Callable[[ThrowawayCheckout], None], tuple[str, ...]]] = {
    "python-lock": (
        lambda checkout: checkout.replace("pyproject.toml", "front-desk = [\n", 'front-desk = [\n    "six",\n'),
        ("lockfile",),
    ),
    "js-lock": (
        lambda checkout: checkout.replace(
            "package.json", '"devDependencies": {', '"devDependencies": {\n    "left-pad": "1.3.0",'
        ),
        ("left-pad",),
    ),
    "python-format": (
        lambda checkout: checkout.write("scripts/laid_out_by_hand.py", "ONE  =  1\n"),
        ("scripts/laid_out_by_hand.py",),
    ),
    "python-lint": (
        lambda checkout: checkout.write("scripts/names_nothing.py", "def nothing() -> object:\n    return undefined\n"),
        ("scripts/names_nothing.py",),
    ),
    "swallowed-errors": (
        lambda checkout: checkout.write(
            "scripts/swallows.py",
            "def swallows() -> None:\n    try:\n        pass\n    except ValueError:\n        pass\n",
        ),
        ("scripts/swallows.py",),
    ),
    "python-types": (
        lambda checkout: checkout.write("scripts/mistyped.py", 'ONE: int = "one"\n'),
        ("scripts/mistyped.py",),
    ),
    "python-imports": (
        python_reaches_past_interfaces,
        ("voicewell.clock.runs_a_command", "voicewell.test_reaching"),
    ),
    "phone-link-types": (
        lambda checkout: checkout.append("phone_page/page/src/phone_link.ts", "export type ByHand = 1;\n"),
        ("ByHand",),
    ),
    "viewer-types": (
        lambda checkout: checkout.append(
            "src/voicewell/benchmark/viewer/page/viewer_file.ts", "export type ByHand = 1;\n"
        ),
        ("ByHand",),
    ),
    "research-index": (
        lambda checkout: checkout.write("docs/research/an-unlisted-note.md", "# An unlisted note\n"),
        ("docs/research/_index.md doesn't list",),
    ),
    "js-lint": (
        javascript_reaches_past_interfaces,
        ("waits_on_the_browser.ts", "drives_a_browser.ts", "phone_page/reaching.test.ts"),
    ),
    "js-types": (
        the_page_uses_what_ships_without_it,
        ("mistyped.ts", "uses_the_try_page.ts", "uses_the_harness.ts"),
    ),
    "look-tokens": (
        lambda checkout: checkout.write("phone_page/page/src/raw.css", ".raw {\n  color: #123456;\n}\n"),
        ("raw.css",),
    ),
    "phone-page-builds": (
        lambda checkout: checkout.append("phone_page/page/src/main.tsx", "export const = ;\n"),
        ("main.tsx",),
    ),
    "viewer-builds": (
        lambda checkout: checkout.append("src/voicewell/benchmark/viewer/page/viewer.tsx", "export const = ;\n"),
        ("viewer.tsx",),
    ),
    "shipped-config": (
        lambda checkout: checkout.replace("src/voicewell/config.toml", "beam = 50\n", 'beam = "fifty"\n'),
        ("beam",),
    ),
    "front-desk-no-ml": (the_front_desk_needs_torch, ("torch==2.8.0",)),
    "front-desk-libraries": (
        lambda checkout: checkout.append(
            "src/voicewell/startups/front_desk.py", "\nimport torch  # noqa: E402, F401\n"
        ),
        ("No module named 'torch'",),
    ),
    "front-desk-image": (
        lambda checkout: checkout.replace(".dockerignore", "src/voicewell/played_table/\n", ""),
        ("src/voicewell/played_table/",),
    ),
    # Split in two, so the check doesn't read this file as an install.
    "cuda-torch": (
        lambda checkout: checkout.write(
            "scripts/rents_a_gpu.sh", "#!/usr/bin/env bash\nuv sync --group " + "session\n"
        ),
        ("scripts/rents_a_gpu.sh",),
    ),
    "shape": (
        lambda checkout: checkout.write("src/voicewell/fixtures.py", "import pytest\n\nREADY = pytest.fixture\n"),
        ("src/voicewell/fixtures.py",),
    ),
    "named-commands": (
        lambda checkout: checkout.append("docs/agents/domain.md", "\nRun `scripts/gone` first.\n"),
        ("docs/agents/domain.md names scripts/gone",),
    ),
    "comment-lengths": (
        comments_say_too_much,
        (
            "scripts/says_too_much.py:2:",
            "phone_page/page/src/says_too_much.ts:1:",
            "phone_page/page/src/says_too_much.ts:5:",
        ),
    ),
    "hang-stop": (
        lambda checkout: checkout.replace(".github/workflows/tests.yml", "timeout-minutes: 15", "timeout-minutes: 1"),
        ("timeout-minutes of 1",),
    ),
    "shellcheck": (
        lambda checkout: checkout.write("scripts/unquoted.sh", "#!/usr/bin/env bash\ncd $1\n"),
        ("scripts/unquoted.sh",),
    ),
}


def wrong_with_its_failure(check: str, folder: Path) -> str:
    """What is wrong with how the check failed on its deliberate breach, in a checkout of its own; nothing, if it named
    the breach, its rule and the fix."""
    if check not in BREACHES:
        return f"{check} has no deliberate breach"
    breach, named = BREACHES[check]
    checkout = throwaway_checkout(folder)
    breach(checkout)
    # The Front desk's own libraries are installed apart, into a place of uv's own, so borrowing doesn't cover them.
    settings = {"UV_NO_SYNC": "0"} if check == "front-desk-libraries" else {}
    ran = checkout.run("scripts/check", check, **settings)
    unsaid = [words for words in ("❌", *named, "\nThe rule: ", "\nTo fix: ") if words not in ran.stdout]
    if ran.returncode != 1 or unsaid:
        return f"{check} exited {ran.returncode} without saying {unsaid}:\n{ran.stdout}{ran.stderr}"
    return ""


class TestFailingOnABreach:
    def test_every_check_fails_on_its_deliberate_breach_saying_its_rule_and_the_fix(self, tmp_path: Path) -> None:
        listed = throwaway_checkout(tmp_path / "listed").run("scripts/check", "no check is named this")
        checks = re.findall(r"(?m)^  ([a-z0-9-]+): ", listed.stderr)
        assert sorted(BREACHES) == sorted(checks), listed.stderr

        # Each check alone runs in seconds; a few at once share the Mac's cores.
        with ThreadPoolExecutor(max_workers=4) as pool:
            wrong = pool.map(lambda check: wrong_with_its_failure(check, tmp_path / check), checks)

        assert "\n".join(said for said in wrong if said) == ""


class TestNamingChecks:
    def test_naming_what_no_check_is_named_is_refused_rather_than_passing_with_none_run(self, tmp_path: Path) -> None:
        ran = throwaway_checkout(tmp_path).run("scripts/check", "nothing of the sort")

        assert ran.returncode == 2
        assert "No Static check's name holds nothing of the sort. The checks are:" in ran.stderr
        assert "  js-types: the Phone page's types\n" in ran.stderr
