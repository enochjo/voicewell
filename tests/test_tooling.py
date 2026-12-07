"""The tooling, from the outside (ADR 150): the scripts that decide which checks run and whether code reaches main, run
as commands on a scratch copy of the repository, with GitHub faked by a fake gh and the clock by a fake sleep."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

# Git in a scratch repository, kept from the Mac's own settings, such as signing commits.
GIT_ALONE = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def scratch_copy(scratch: Path, *paths: str) -> Path:
    """A scratch folder holding these files of the repository at the same places, so a script there runs on it."""
    for path in paths:
        (scratch / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / path, scratch / path)
    return scratch


class ScratchRepository:
    """A git repository holding what-changed, to commit changes to and ask what they touch."""

    def __init__(self, folder: Path) -> None:
        self.folder = scratch_copy(folder, "scripts/what-changed")
        self.git("init", "--quiet", "--initial-branch=main")
        self.first = self.commit({})

    def git(self, *arguments: str) -> str:
        return self.run("git", "-c", "user.name=Scratch", "-c", "user.email=scratch@voicewell.test", *arguments)

    def run(self, *command: str) -> str:
        """What a command run in the repository printed; a failure fails the test."""
        ran = subprocess.run(
            command, cwd=self.folder, env=os.environ | GIT_ALONE, capture_output=True, text=True, check=True
        )
        return ran.stdout.strip()

    def commit(self, files: dict[str, str]) -> str:
        """Writes the files, by their path from the repository's root, commits everything, and gives the commit."""
        for path, text in files.items():
            (self.folder / path).parent.mkdir(parents=True, exist_ok=True)
            (self.folder / path).write_text(text)
        self.git("add", "--all")
        self.git("commit", "--quiet", "--allow-empty", "--message", "A change")
        return self.git("rev-parse", "HEAD")

    def what_changed(self, *commits: str) -> str:
        return self.run("scripts/what-changed", *commits)


class TestWhatAChangeTouches:
    def test_documents_alone_or_nothing_need_no_check(self, tmp_path: Path) -> None:
        repository = ScratchRepository(tmp_path)

        assert repository.what_changed(repository.first) == "documents"
        repository.commit({"GLOSSARY.md": "A word.", "docs/adr/0100-a-decision.md": "A decision.", "docs/a.txt": "."})
        assert repository.what_changed(repository.first) == "documents"

    def test_anything_else_needs_every_check(self, tmp_path: Path) -> None:
        repository = ScratchRepository(tmp_path)

        # Code, the Bench's included, a script, and a new folder, each beside a document.
        for path in ("src/voicewell/clock.py", "src/voicewell/bench/rental.py", "scripts/bench", "new_folder/a.py"):
            change = repository.commit({path: "x = 1", "README.md": "A word."})
            assert repository.what_changed(repository.first, change) == "other", path
            # The later commit is HEAD unless named.
            assert repository.what_changed(repository.first) == "other", path
            repository.git("reset", "--quiet", "--hard", repository.first)


# GitHub's one fake: gh, answering the calls scripts/merge makes from a pull request kept in a JSON file, and reading
# each answer with --jq as gh does. A call it doesn't know fails loudly, so a new call in merge shows here.
FAKE_GH = r"""
import json, os, re, sys
import jq

github_file = os.environ["FAKE_GITHUB"]
with open(github_file) as file:
    github = json.load(file)
pull_request = github["pull_request"]
head = github["head"]
place = r"repos/\{owner\}/\{repo\}/"


def answer(value, arguments):
    if "--jq" not in arguments:
        print(json.dumps(value))
        return
    for result in jq.compile(arguments[arguments.index("--jq") + 1]).input_value(value).all():
        print(result if isinstance(result, str) else json.dumps(result))


def keep():
    with open(github_file, "w") as file:
        json.dump(github, file)


match sys.argv[1:]:
    case ["pr", "view", number, *rest] if int(number) == pull_request["number"]:
        answer(pull_request | {"headRefOid": head["sha"]}, rest)
    case ["api", path, *rest] if re.fullmatch(place + r"commits/heads/" + pull_request["baseRefName"], path):
        answer({"sha": github["base"][-1]}, rest)
    case ["api", path, *rest] if (compared := re.fullmatch(place + r"compare/(\w+)\.\.\.(\w+)", path)):
        if compared[2] != head["sha"]:
            sys.exit("the fake gh compares only with the pull request's head")
        answer({"behind_by": github["base"].index(compared[1]) - github["base"].index(head["took_in"])}, rest)
    case ["api", path, *rest] if (runs := re.fullmatch(place + r"commits/(\w+)/check-runs\?per_page=100", path)):
        answer({"check_runs": github["check_runs"].get(runs[1], [])}, rest)
    case ["api", path, *rest] if (workflow := re.fullmatch(place + r"actions/workflows/(checks|tests)\.yml", path)):
        answer({"state": github["workflows"][workflow[1]]}, rest)
    case ["pr", "update-branch", number] if int(number) == pull_request["number"]:
        if github["update_conflicts"]:
            sys.exit("merge conflict between base and head")
        head.update(sha=github["sha_after_update"], took_in=github["base"][-1])
        keep()
    case ["pr", "merge", number, "--squash", "--match-head-commit", sha] if int(number) == pull_request["number"]:
        if sha != head["sha"]:
            sys.exit("Head branch was modified")
        github["merged"] = {"how": "squash", "commit": sha}
        pull_request["state"] = "MERGED"
        keep()
    case _:
        sys.exit(f"the fake gh doesn't know: gh {' '.join(sys.argv[1:])}")
"""

# The clock's fake for a shell script: sleep returns at once, and adds up the seconds it was asked to wait.
FAKE_SLEEP = """#!/usr/bin/env bash
echo "$1" >> "$FAKE_SLEPT"
"""

PULL_REQUEST = 42
BRANCH_TIP = "b1" * 20
UPDATED_TIP = "b2" * 20
MAIN_TAKEN_IN = "a1" * 20


def a_check(name: str, conclusion: str = "success") -> dict[str, Any]:
    """One finished check run on a commit, as GitHub's API lists it."""
    return {
        "name": name,
        "status": "completed",
        "conclusion": conclusion,
        "html_url": f"https://github.com/enochjo/voicewell/runs/{name}",
    }


class FakeGitHub:
    """GitHub as gh sees it, holding one open pull request into main whose branch is at BRANCH_TIP and has taken in
    main up to MAIN_TAKEN_IN, main's tip, with no check run yet; merge runs in a scratch repository, with the fakes of gh
    and sleep first on its path."""

    def __init__(self, folder: Path) -> None:
        self.repository = scratch_copy(folder / "repository", "scripts/merge")
        self.file = folder / "github.json"
        self.slept_file = folder / "slept"
        tools = folder / "tools"
        tools.mkdir()
        (tools / "gh").write_text(f"#!{sys.executable}\n{FAKE_GH}")
        (tools / "sleep").write_text(FAKE_SLEEP)
        for tool in tools.iterdir():
            tool.chmod(0o755)
        self.path = f"{tools}{os.pathsep}{os.environ['PATH']}"
        self.github: dict[str, Any] = {
            "pull_request": {
                "number": PULL_REQUEST,
                "state": "OPEN",
                "isDraft": False,
                "baseRefName": "main",
                "url": f"https://github.com/enochjo/voicewell/pull/{PULL_REQUEST}",
            },
            "head": {"sha": BRANCH_TIP, "took_in": MAIN_TAKEN_IN},
            # Main's commits, oldest first.
            "base": [MAIN_TAKEN_IN],
            "check_runs": {},
            "update_conflicts": False,
            "sha_after_update": UPDATED_TIP,
            # Each workflow's state as GitHub's API names it: "active", or "disabled_manually" once switched off.
            "workflows": {"checks": "active", "tests": "active"},
        }

    def merge(self) -> subprocess.CompletedProcess[str]:
        """Runs scripts/merge on the pull request, and reads back the state it left GitHub in."""
        self.file.write_text(json.dumps(self.github))
        merging = subprocess.run(
            ["scripts/merge", str(PULL_REQUEST)],
            cwd=self.repository,
            env=os.environ | {"PATH": self.path, "FAKE_GITHUB": str(self.file), "FAKE_SLEPT": str(self.slept_file)},
            capture_output=True,
            text=True,
            # With sleep faked, a merge that hasn't ended in a minute is going round forever.
            timeout=60,
        )
        self.github = json.loads(self.file.read_text())
        return merging

    def checks_on(self, commit: str, *checks: dict[str, Any]) -> None:
        self.github["check_runs"][commit] = list(checks)

    def merged(self) -> Any:
        """How the pull request was merged, and at which commit; None while it isn't."""
        return self.github.get("merged")


class TestMerging:
    def test_a_green_pull_request_up_to_date_with_main_is_squash_merged_at_the_commit_its_checks_ran_on(
        self, tmp_path: Path
    ) -> None:
        github = FakeGitHub(tmp_path)
        github.checks_on(BRANCH_TIP, a_check("checks"), a_check("tests"), a_check("a skipped one", "skipped"))

        merging = github.merge()

        assert merging.returncode == 0, merging.stderr
        assert github.merged() == {"how": "squash", "commit": BRANCH_TIP}

    def test_a_red_check_refuses_naming_the_check_and_where_to_read_it(self, tmp_path: Path) -> None:
        github = FakeGitHub(tmp_path)
        github.checks_on(BRANCH_TIP, a_check("lint"), a_check("tests", "failure"))

        merging = github.merge()

        assert merging.returncode == 1
        assert "tests: failure, read it at https://github.com/enochjo/voicewell/runs/tests" in merging.stderr
        assert "lint" not in merging.stderr
        assert github.merged() is None
