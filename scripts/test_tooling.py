"""The tooling, from the outside: the entry commands an agent runs, each run in a throwaway clone of this checkout as it
stands, uncommitted changes included, whose remote is a bare repository in the test's own folder."""

import ctypes
import json
import os
import re
import resource
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from project_settings import ROOT, SEAM_TEST


def as_an_agent(**settings: str) -> dict[str, str]:
    """The environment an agent's command gets, rather than this test's, with these settings changed."""
    return {name: value for name, value in os.environ.items() if name != "VIRTUAL_ENV"} | settings


def run(command: list[str], where: Path, **settings: str) -> subprocess.CompletedProcess[str]:
    """Runs a command as an agent would, with these settings changed."""
    return subprocess.run(command, cwd=where, env=as_an_agent(**settings), capture_output=True, text=True, check=False)


def started(command: list[str], where: Path, ledger: Path) -> subprocess.Popen[str]:
    """Starts a command as an agent would, alone on its own Mac, whose memory budget is kept in `ledger`."""
    environment = as_an_agent(VOICEWELL_MEMORY_LEDGER=str(ledger))
    environment.pop("VOICEWELL_RUN", None)
    return subprocess.Popen(
        command, cwd=where, env=environment, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )


def git(where: Path, *arguments: str) -> str:
    return subprocess.run(["git", *arguments], cwd=where, capture_output=True, text=True, check=True).stdout


def commit(where: Path, message: str) -> None:
    """Commits everything added, as a stand-in author, even when that changes nothing."""
    author = ["-c", "user.name=Test", "-c", "user.email=test@example.com"]
    git(where, *author, "commit", "--quiet", "--allow-empty", "--message", message)


def copied(source: Path, to: Path) -> None:
    """Copies a folder as it stands, at once where the disk can share the files' contents until either side changes."""
    if sys.platform == "darwin":
        # APFS copies a whole folder in one call; cp -c copies file by file, as slowly as installing them.
        if ctypes.CDLL(None, use_errno=True).clonefile(os.fsencode(source), os.fsencode(to), 0) != 0:
            raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()), str(to))
    else:
        subprocess.run(["cp", "-a", "--reflink=auto", str(source), str(to)], check=True)


@dataclass(frozen=True)
class Clones:
    """Throwaway clones of this checkout as it stands, each committed on main and pushed to its own remote, made in a
    fraction of a second from one clone made for the whole seam."""

    made: Path

    def fresh(self, folder: Path) -> Path:
        """A clone with no libraries installed, as a new worktree has."""
        folder.mkdir(parents=True, exist_ok=True)
        copied(self.made / "remote.git", folder / "remote.git")
        copy = folder / "voicewell"
        copied(self.made / "voicewell", copy)
        git(copy, "remote", "set-url", "origin", str(folder / "remote.git"))
        return copy

    def installed(self, folder: Path) -> Path:
        """A clone whose libraries are installed from its lock files, as an entry command leaves them."""
        copy = self.fresh(folder)
        copied(self.made / "node_modules", copy / "node_modules")
        # Its Python libraries are shared: clones' own copies were most of a seam run's million files, minutes to delete.
        (copy / ".venv").symlink_to(self.made / "python")
        return copy


@pytest.fixture(scope="module")
def clones(tmp_path_factory: pytest.TempPathFactory) -> Clones:
    made = tmp_path_factory.mktemp("clone")
    remote = made / "remote.git"
    git(made, "init", "--quiet", "--bare", str(remote))
    copy = made / "voicewell"
    git(made, "clone", "--quiet", "--no-checkout", str(ROOT), str(copy))
    git(copy, "checkout", "--quiet", "-b", "main")
    git(copy, "rm", "-r", "--quiet", "--cached", "--ignore-unmatch", ".")
    kept = git(ROOT, "ls-files", "--cached", "--others", "--exclude-standard").splitlines()
    for path in kept:
        if (ROOT / path).is_file():
            (copy / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / path, copy / path)
    git(copy, "add", "--all")
    commit(copy, "As it stands")
    git(copy, "remote", "set-url", "origin", str(remote))
    git(copy, "push", "--quiet", "--no-verify", "origin", "main")
    git(copy, "config", "core.hooksPath", "scripts/git-hooks")
    # A link to the shared Python libraries is no change to the clone, as their folder isn't.
    with (copy / ".git/info/exclude").open("a") as excluded:
        excluded.write(".venv\n")
    # Installed beside the clone, so a fresh clone has none.
    beside = as_an_agent(UV_PROJECT_ENVIRONMENT=str(made / "python"))
    for install in (
        ["uv", "sync", "--locked", "--quiet"],
        ["uv", "run", "--locked", "npm", "ci", "--prefer-offline", "--no-audit", "--no-fund", "--loglevel=error"],
    ):
        subprocess.run(install, cwd=copy, env=beside, check=True)
    (copy / "node_modules").rename(made / "node_modules")
    return Clones(made)


@dataclass(frozen=True)
class FirstCheck:
    """The first run of the Static checks in a fresh clone, on a branch whose one commit changes a file that isn't a
    document, so a push of it is checked."""

    copy: Path
    running: subprocess.Popen[bytes]
    said: Path

    def ran(self) -> subprocess.CompletedProcess[str]:
        """What it said and how it ended, once it has."""
        self.running.wait()
        stdout, stderr = (self.said / "stdout").read_text(), (self.said / "stderr").read_text()
        return subprocess.CompletedProcess(self.running.args, self.running.returncode, stdout, stderr)


# A full run of the Static checks in a fresh clone takes about a minute, so it starts before the seam's first test and
# the tests before the two that read it run meanwhile.
@pytest.fixture(scope="module", autouse=True)
def first_check(clones: Clones, tmp_path_factory: pytest.TempPathFactory) -> Iterator[FirstCheck]:
    folder = tmp_path_factory.mktemp("checked")
    copy = clones.fresh(folder)
    git(copy, "checkout", "--quiet", "-b", "work")
    with (copy / ".gitignore").open("a") as ignored:
        ignored.write("# Not a document, so a push of it is checked.\n")
    git(copy, "add", "--all")
    commit(copy, "A change to check")
    with (folder / "stdout").open("w") as stdout, (folder / "stderr").open("w") as stderr:
        running = subprocess.Popen(
            ["scripts/check"], cwd=copy, env=as_an_agent(), stdout=stdout, stderr=stderr, start_new_session=True
        )
    yield FirstCheck(copy, running, folder)
    # Only some of the seam's tests ran, none of them the two that read it.
    if running.poll() is None:
        os.killpg(running.pid, signal.SIGKILL)
        running.wait()


def only_seams(copy: Path, *kept: str) -> None:
    """Deletes every test file but these, so the Tests are only these seams."""
    for path in git(copy, "ls-files").splitlines():
        if path not in kept and SEAM_TEST.search(path):
            (copy / path).unlink()


def holding(copy: Path, megabytes: int, budget: int, shared: Path) -> None:
    """Leaves one seam alone, reserving `megabytes` of a `budget`, whose test writes "<checkout> started" to `shared`'s
    order file and holds on until `shared` holds a file named "let go", then writes "<checkout> ended"."""
    (copy / "scripts/test_holding.py").write_text(
        "import time\n"
        "from pathlib import Path\n\n"
        f"MEMORY_MB = {megabytes}\n"
        f"SHARED = Path({str(shared)!r})\n\n\n"
        "def test_holds_until_let_go() -> None:\n"
        f"    with (SHARED / 'order').open('a') as order:\n        order.write('{copy.parent.name} started\\n')\n"
        "    while not (SHARED / 'let go').exists():\n        time.sleep(0.1)\n"
        f"    with (SHARED / 'order').open('a') as order:\n        order.write('{copy.parent.name} ended\\n')\n"
    )
    only_seams(copy, "scripts/test_holding.py")
    settings = (copy / "pyproject.toml").read_text()
    settings = re.sub(r"(?m)^budget-mb = \d+$", f"budget-mb = {budget}", settings)
    (copy / "pyproject.toml").write_text(settings)


def said_once_started(shared: Path, line: str) -> None:
    """Returns once `shared`'s order file holds `line`, failing after a minute."""
    order = shared / "order"
    for _ in range(600):
        if order.exists() and line in order.read_text().splitlines():
            return
        time.sleep(0.1)
    raise AssertionError(f"{line!r} never came")


class TestRunningTheTests:
    def test_the_tests_pass_with_the_languages_seam_loading_its_model(self, tmp_path: Path, clones: Clones) -> None:
        copy = clones.installed(tmp_path)
        only_seams(copy, "src/voicewell/test_languages.py")

        ran = run(["scripts/test"], copy)

        assert ran.returncode == 0, ran.stdout + ran.stderr
        assert "passed  src/voicewell/test_languages.py" in ran.stdout

    def test_a_failing_seam_does_not_stop_the_later_seams_and_each_is_reported(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = clones.installed(tmp_path)
        (copy / "scripts/test_broken.py").write_text("def test_breaks() -> None:\n    assert False\n")
        only_seams(copy, "scripts/test_broken.py", "phone_page/page.test.ts")

        ran = run(["scripts/test"], copy)

        assert ran.returncode == 1
        assert "failed  scripts/test_broken.py" in ran.stdout
        assert "passed  phone_page/page.test.ts" in ran.stdout

    def test_naming_seam_files_runs_only_those_seams(self, tmp_path: Path, clones: Clones) -> None:
        copy = clones.installed(tmp_path)
        (copy / "scripts/test_broken.py").write_text("def test_breaks() -> None:\n    assert False\n")
        only_seams(copy, "scripts/test_broken.py", "phone_page/page.test.ts")

        ran = run(["scripts/test", "phone_page/page.test.ts"], copy)

        assert ran.returncode == 0, ran.stdout + ran.stderr
        assert "passed  phone_page/page.test.ts" in ran.stdout
        assert "test_broken" not in ran.stdout

    def test_naming_a_file_that_is_no_seam_is_refused_with_the_seams(self, tmp_path: Path, clones: Clones) -> None:
        copy = clones.installed(tmp_path)
        only_seams(copy, "phone_page/page.test.ts")

        ran = run(["scripts/test", "tests/nothing.py"], copy)

        assert ran.returncode == 2
        assert "tests/nothing.py is no test seam" in ran.stderr
        assert "phone_page/page.test.ts" in ran.stderr


class TestRunningSomeStaticChecks:
    def test_naming_part_of_a_checks_name_runs_only_the_checks_named_so(self, tmp_path: Path, clones: Clones) -> None:
        copy = clones.installed(tmp_path)

        ran = run(["scripts/check", "Hang stop", "research notes"], copy)

        assert ran.returncode == 0, ran.stdout + ran.stderr
        assert ran.stdout.splitlines() == [
            "✅ the research notes' list matches the notes (run uv run python scripts/research_index.py write if not)",
            "✅ the GitHub guard and the merge's wait outlast the Tests' Hang stop",
        ]

    def test_naming_what_no_check_is_named_is_refused_with_the_checks(self, tmp_path: Path, clones: Clones) -> None:
        copy = clones.installed(tmp_path)

        ran = run(["scripts/check", "nothing of the sort"], copy)

        assert ran.returncode == 2
        assert "No Static check's name holds nothing of the sort. The checks are:" in ran.stderr
        assert "  js-types: the Phone page's types\n" in ran.stderr


class TestCatchingStaleInstructions:
    def test_a_document_naming_a_missing_command_fails_the_static_checks_naming_both(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = clones.installed(tmp_path)
        with (copy / "docs/agents/domain.md").open("a") as document:
            document.write("\nRun `scripts/gone` first.\n")

        ran = run(["scripts/check", "name only commands that exist"], copy)

        assert ran.returncode == 1
        assert "docs/agents/domain.md names scripts/gone, which doesn't exist" in ran.stdout


class TestCheckingCommentLengths:
    def test_a_typescript_comment_over_its_length_fails_the_static_checks_naming_the_rule(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = clones.installed(tmp_path)
        page = copy / "phone_page/page/src"
        (page / "says_too_much.ts").write_text(
            "/** Gives one.\n * Then says how,\n * at length. */\n"
            "export function one(): number {\n"
            "  // Why,\n  // and why again,\n  // and once more.\n"
            "  return `${1}/** not a comment */`.length;\n"
            "}\n"
        )
        (page / "shows_too_much.tsx").write_text(
            "/**\n * Shows nothing.\n * Then says how,\n * at length.\n */\nexport const Nothing = () => <div />;\n"
        )

        ran = run(["scripts/check", "comments state their promise"], copy)

        assert ran.returncode == 1
        said = ran.stdout
        promise, why = "(An interface comment states its promise, briefly)", "(An inside comment says why, in a line)"
        assert f"phone_page/page/src/says_too_much.ts:1: one's comment has 3 lines, over 2 {promise}" in said
        assert f"phone_page/page/src/says_too_much.ts:5: 3 comment lines in a row, over 2 {why}" in said
        assert f"phone_page/page/src/shows_too_much.tsx:1: Nothing's comment has 3 lines, over 2 {promise}" in said
        assert "not a comment" not in said


def appended(copy: Path, path: str, text: str) -> None:
    with (copy / path).open("a") as file:
        file.write(text)


def written(copy: Path, path: str, text: str) -> None:
    (copy / path).parent.mkdir(parents=True, exist_ok=True)
    (copy / path).write_text(text)


def replaced(copy: Path, path: str, old: str, new: str) -> None:
    text = (copy / path).read_text()
    assert old in text, f"{path} no longer holds {old!r}, which this breach replaces"
    (copy / path).write_text(text.replace(old, new, 1))


def stale_front_desk_lock(copy: Path) -> None:
    """Gives the Front desk's group PyTorch, and locks it so."""
    replaced(copy, "pyproject.toml", "front-desk = [\n", 'front-desk = [\n    "torch==2.8.0",\n')
    subprocess.run(["uv", "lock", "--offline", "--quiet"], cwd=copy, env=as_an_agent(), check=True)


# Each Static check's deliberate breach, by the check's id, with the rule its failure must name.
BREACHES: dict[str, tuple[Callable[[Path], None], str]] = {
    "python-lock": (
        lambda copy: replaced(copy, "pyproject.toml", "front-desk = [\n", 'front-desk = [\n    "six",\n'),
        "CODING_STANDARDS.md, Lock files and generated files match what they are made from",
    ),
    "js-lock": (
        lambda copy: replaced(
            copy, "package.json", '"devDependencies": {', '"devDependencies": {\n    "left-pad": "1.3.0",'
        ),
        "CODING_STANDARDS.md, Lock files and generated files match what they are made from",
    ),
    "python-format": (
        lambda copy: written(copy, "scripts/laid_out_by_hand.py", "ONE  =  1\n"),
        "CODING_STANDARDS.md, The formatter decides layout, and the linter's bug rules hold",
    ),
    "python-lint": (
        lambda copy: written(copy, "scripts/names_nothing.py", "def nothing() -> object:\n    return undefined\n"),
        "CODING_STANDARDS.md, The formatter decides layout, and the linter's bug rules hold",
    ),
    "swallowed-errors": (
        lambda copy: written(
            copy,
            "scripts/swallows.py",
            "def swallows() -> None:\n    try:\n        pass\n    except ValueError:\n        pass\n",
        ),
        "CODING_STANDARDS.md, Define errors out of existence",
    ),
    "python-types": (
        lambda copy: written(copy, "scripts/mistyped.py", 'ONE: int = "one"\n'),
        "CODING_STANDARDS.md, Make illegal states unrepresentable",
    ),
    "python-imports": (
        lambda copy: written(
            copy, "src/voicewell/clock/runs_a_command.py", "import subprocess\n\nRUN = subprocess.run\n"
        ),
        "CODING_STANDARDS.md, Outside systems are ports, handed in",
    ),
    "phone-link-types": (
        lambda copy: appended(copy, "phone_page/page/src/phone_link.ts", "export type ByHand = 1;\n"),
        "CODING_STANDARDS.md, Lock files and generated files match what they are made from",
    ),
    "viewer-types": (
        lambda copy: appended(copy, "src/voicewell/benchmark/viewer/page/viewer_file.ts", "export type ByHand = 1;\n"),
        "CODING_STANDARDS.md, Lock files and generated files match what they are made from",
    ),
    "research-index": (
        lambda copy: written(copy, "docs/research/an-unlisted-note.md", "# An unlisted note\n"),
        "CODING_STANDARDS.md, Lock files and generated files match what they are made from",
    ),
    "js-lint": (
        lambda copy: written(
            copy,
            "phone_page/page/src/waits.ts",
            "export const later = (then: () => void): number => setTimeout(then);\n",
        ),
        "CODING_STANDARDS.md, Outside systems are ports, handed in",
    ),
    "js-types": (
        lambda copy: written(copy, "phone_page/page/src/mistyped.ts", 'export const one: number = "one";\n'),
        "CODING_STANDARDS.md, Make illegal states unrepresentable",
    ),
    "look-tokens": (
        lambda copy: written(copy, "phone_page/page/src/raw.css", ".raw {\n  color: #123456;\n}\n"),
        "DESIGN_STANDARDS.md, Every visual value is a named token",
    ),
    "phone-page-builds": (
        lambda copy: appended(copy, "phone_page/page/src/main.tsx", "export const = ;\n"),
        "CODING_STANDARDS.md, What ships builds and starts on its own libraries",
    ),
    "viewer-builds": (
        lambda copy: appended(copy, "src/voicewell/benchmark/viewer/page/viewer.tsx", "export const = ;\n"),
        "CODING_STANDARDS.md, What ships builds and starts on its own libraries",
    ),
    "shipped-config": (
        lambda copy: replaced(copy, "src/voicewell/config.toml", "beam = 50\n", 'beam = "fifty"\n'),
        "CODING_STANDARDS.md, What ships builds and starts on its own libraries",
    ),
    "front-desk-no-ml": (
        stale_front_desk_lock,
        "CODING_STANDARDS.md, What ships builds and starts on its own libraries",
    ),
    "front-desk-libraries": (
        lambda copy: appended(copy, "src/voicewell/startups/front_desk.py", "\nimport torch  # noqa: E402, F401\n"),
        "CODING_STANDARDS.md, What ships builds and starts on its own libraries",
    ),
    "front-desk-image": (
        lambda copy: replaced(copy, ".dockerignore", "src/voicewell/played_table/\n", ""),
        "CODING_STANDARDS.md, What ships builds and starts on its own libraries",
    ),
    # Split in two, so the check doesn't read this file as an install.
    "cuda-torch": (
        lambda copy: written(copy, "scripts/rents_a_gpu.sh", "#!/usr/bin/env bash\nuv sync --group " + "session\n"),
        "CODING_STANDARDS.md, What ships builds and starts on its own libraries",
    ),
    "shape": (
        lambda copy: written(copy, "src/voicewell/ready_for_tests.py", "import pytest\n\nREADY = pytest.fixture\n"),
        "CODING_STANDARDS.md, Every program is a seam",
    ),
    "named-commands": (
        lambda copy: appended(copy, "docs/agents/domain.md", "\nRun `scripts/gone` first.\n"),
        "CODING_STANDARDS.md, The documents agents follow name only commands that exist",
    ),
    "comment-lengths": (
        lambda copy: written(
            copy,
            "scripts/says_too_much.py",
            'def one() -> int:\n    """Gives one.\n    Then says how,\n    at length."""\n    return 1\n',
        ),
        "CODING_STANDARDS.md, An interface comment states its promise, briefly",
    ),
    "hang-stop": (
        lambda copy: replaced(copy, ".github/workflows/tests.yml", "timeout-minutes: 15", "timeout-minutes: 1"),
        "CODING_STANDARDS.md, A test guards a promise a host or listener would notice",
    ),
    "shellcheck": (
        lambda copy: written(copy, "scripts/unquoted.sh", "#!/usr/bin/env bash\ncd $1\n"),
        "CODING_STANDARDS.md, The formatter decides layout, and the linter's bug rules hold",
    ),
    "merge-markers": (
        lambda copy: appended(copy, "GLOSSARY.md", "<<<<<<< HEAD\nOurs.\n=======\nTheirs.\n>>>>>>> theirs\n"),
        "CODING_STANDARDS.md, No committed file holds a merge-conflict marker",
    ),
    "checked-rules": (
        lambda copy: appended(copy, "CODING_STANDARDS.md", "\n**A rule held by nothing.** It holds. *Checked.*\n"),
        "CODING_STANDARDS.md, Every checked rule names its checks, and every check proves it can fail",
    ),
}


def failed_on_its_breach(check: str, clones: Clones, folder: Path) -> str:
    """What is wrong with how the check failed on its deliberate breach, in a clone of its own: nothing, if it did,
    naming its rule."""
    if check not in BREACHES:
        return f"{check} has no deliberate breach"
    breach, rule = BREACHES[check]
    copy = clones.installed(folder)
    breach(copy)
    ran = run(["scripts/check", check], copy)
    said = ran.stdout + ran.stderr
    if ran.returncode != 1 or "❌" not in ran.stdout:
        return f"{check} didn't fail on its breach:\n{said}"
    if f"It breaks {rule}" not in ran.stdout:
        return f"{check} failed without naming {rule}:\n{said}"
    return ""


class TestEveryCheckProvesItCanFail:
    def test_a_checked_rule_naming_no_check_and_a_check_holding_no_rule_both_fail_the_static_checks(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = clones.installed(tmp_path)
        appended(copy, "DESIGN_STANDARDS.md", "\n**A rule held by nothing.** It holds. *Checked.*\n")
        replaced(
            copy,
            "scripts/check",
            "\nif ((!ran)); then",
            '\ncheck unruled "a check holding no rule" true\nif ((!ran)); then',
        )

        ran = run(["scripts/check", "checked-rules"], copy)

        assert ran.returncode == 1
        lines = ran.stdout.splitlines()
        assert any("DESIGN_STANDARDS.md" in line and "A rule held by nothing" in line for line in lines), ran.stdout
        assert any("unruled" in line for line in lines), ran.stdout

    def test_every_check_fails_on_its_deliberate_breach_naming_its_rule(self, tmp_path: Path, clones: Clones) -> None:
        listed = run(["scripts/check", "no check is named this"], clones.installed(tmp_path / "listed"))
        checks = re.findall(r"(?m)^  ([a-z0-9-]+): ", listed.stderr)
        assert len(checks) > 20, listed.stderr

        # Each check alone runs in seconds; a few at once share the Mac's cores.
        with ThreadPoolExecutor(max_workers=4) as pool:
            wrong = pool.map(lambda check: failed_on_its_breach(check, clones, tmp_path / check), checks)

        assert [said for said in wrong if said] == []
        assert sorted(BREACHES) == sorted(checks)


class TestPushing:
    def test_a_branch_sharing_no_history_with_the_remote_is_explained_and_checked_in_full(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = clones.installed(tmp_path)
        git(copy, "checkout", "--quiet", "--orphan", "lonely")
        # Stands in for the Static checks, which this test doesn't run, saying what it was asked to check.
        (copy / "scripts/check").write_text("#!/usr/bin/env bash\necho 'The Static checks ran.'\n")
        git(copy, "add", "--all")
        commit(copy, "Alone")

        pushed = run(["git", "push", "origin", "lonely"], copy)

        assert pushed.returncode == 0, pushed.stdout + pushed.stderr
        said = pushed.stdout + pushed.stderr
        assert "this branch shares no history with the remote" in said
        assert "The Static checks ran." in said

    def test_a_push_adding_only_images_counts_as_documents_and_runs_no_checks(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = clones.installed(tmp_path)
        git(copy, "checkout", "--quiet", "-b", "pictures")
        (copy / "phone_page/a-picture.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        git(copy, "add", "--all")
        commit(copy, "A picture")

        pushed = run(["git", "push", "origin", "pictures"], copy)

        assert pushed.returncode == 0, pushed.stdout + pushed.stderr
        assert "Only documents changed" in pushed.stdout + pushed.stderr


class TestSharingTheMac:
    def test_two_runs_that_dont_fit_together_take_turns_and_the_one_that_waited_says_so_last(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        ledger = tmp_path / "ledger"
        first, second = clones.installed(tmp_path / "first"), clones.installed(tmp_path / "second")
        holding(first, megabytes=600, budget=1000, shared=tmp_path)
        holding(second, megabytes=600, budget=1000, shared=tmp_path)
        # The second run sets itself up once beforehand, so later it reaches its test within a second or two.
        (tmp_path / "let go").touch()
        run(["scripts/test"], second, VOICEWELL_MEMORY_LEDGER=str(ledger))
        (tmp_path / "let go").unlink()
        (tmp_path / "order").unlink()

        running = started(["scripts/test"], first, ledger)
        try:
            said_once_started(tmp_path, "first started")
            waiting = started(["scripts/test"], second, ledger)
            # Long enough for the second run to start its test, were it let.
            time.sleep(5)
        finally:
            (tmp_path / "let go").touch()
        ran_first, _ = running.communicate(timeout=120)
        ran_second, said_second = waiting.communicate(timeout=120)

        assert running.returncode == 0, ran_first
        assert waiting.returncode == 0, ran_second + said_second
        order = (tmp_path / "order").read_text().splitlines()
        assert order == ["first started", "first ended", "second started", "second ended"]
        last = ran_second.strip().splitlines()[-1]
        assert re.fullmatch(rf"this run waited \d+ s for run \d+ in {re.escape(str(first))}", last), ran_second
        assert float(records(second)[-1]["wait s"]) >= 2

    def test_the_phone_pages_unit_tests_never_wait_behind_a_drawing_holding_the_whole_budget(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        ledger = tmp_path / "ledger"
        drawing, page = clones.installed(tmp_path / "drawing"), clones.installed(tmp_path / "page")
        holding(drawing, megabytes=1000, budget=1000, shared=tmp_path)
        (page / "pyproject.toml").write_text((drawing / "pyproject.toml").read_text())

        running = started(["scripts/test"], drawing, ledger)
        try:
            said_once_started(tmp_path, "drawing started")
            tested = run(["scripts/test", "phone_page/page.test.ts"], page, VOICEWELL_MEMORY_LEDGER=str(ledger))
        finally:
            (tmp_path / "let go").touch()
        running.communicate(timeout=120)

        assert tested.returncode == 0, tested.stdout + tested.stderr
        assert "waited" not in tested.stdout + tested.stderr
        assert float(records(page)[-1]["wait s"]) == 0

    def test_a_second_run_from_the_same_checkout_is_refused_at_once(self, tmp_path: Path, clones: Clones) -> None:
        ledger = tmp_path / "ledger"
        copy = clones.installed(tmp_path / "first")
        holding(copy, megabytes=0, budget=1000, shared=tmp_path)

        running = started(["scripts/test"], copy, ledger)
        try:
            said_once_started(tmp_path, "first started")
            again = started(["uv", "run", "--locked", "pytest", "scripts/test_holding.py"], copy, ledger)
            _, refused = again.communicate(timeout=60)
        finally:
            (tmp_path / "let go").touch()
        ran, _ = running.communicate(timeout=120)

        assert again.returncode != 0
        assert re.search(rf"refused: run \d+ in {re.escape(str(copy))} is already", refused), refused
        assert running.returncode == 0, ran
        assert (tmp_path / "order").read_text().splitlines() == ["first started", "first ended"]


class TestDeclaredPrograms:
    def test_the_page_reaches_nothing_beyond_its_own_libraries_and_the_world(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = clones.installed(tmp_path)
        page = copy / "phone_page/page/src"
        (page / "uses_the_try_page.ts").write_text('export { SCENES } from "../../scripted/src/scenes";\n')
        (page / "waits_on_the_browser.ts").write_text(
            "export const later = (then: () => void): number => setTimeout(then);\n"
        )
        (page / "drives_a_browser.ts").write_text('export { webkit } from "playwright";\n')
        (page / "uses_the_harness.ts").write_text('export { explore } from "../../harness/src/harness";\n')

        types = run(["scripts/check", "js-types"], copy)
        lint = run(["scripts/check", "js-lint"], copy)

        assert types.returncode == 1
        assert "uses_the_try_page.ts" in types.stdout
        assert "uses_the_harness.ts" in types.stdout
        assert lint.returncode == 1
        assert "waits_on_the_browser.ts" in lint.stdout
        assert "drives_a_browser.ts" in lint.stdout


class TestEveryProgramIsASeam:
    def test_a_test_reaching_past_a_programs_interface_fails_the_static_checks_in_either_language(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = clones.installed(tmp_path)
        (copy / "phone_page/reaching.test.ts").write_text(
            'import { expect, test } from "vitest";\n'
            'import { realWorld } from "./page/src/real_world";\n\n'
            'test("reaches inside the Page", () => {\n  expect(realWorld).toBeDefined();\n});\n'
        )
        (copy / "src/voicewell/test_reaching.py").write_text(
            "from voicewell.phone_link.messages import __name__ as inside\n\n\n"
            "def test_reaches_inside_the_phone_link() -> None:\n    assert inside\n"
        )
        (copy / "src/voicewell/fixtures.py").write_text("import pytest\n\nREADY = pytest.fixture\n")

        ran = run(["scripts/check", "the Phone page's format and lint", "layers", "named as one"], copy)

        assert ran.returncode == 1
        said = ran.stdout
        assert "❌ the Phone page's format and lint" in said
        assert "phone_page/reaching.test.ts" in said
        assert "❌ layers" in said
        assert "voicewell.test_reaching" in said
        assert "❌ every test is named as one" in said
        assert "src/voicewell/fixtures.py" in said


def committed_with_one_quick_seam(clones: Clones, folder: Path) -> Path:
    """A clone whose Tests are one seam of one passing test, committed, so its checkout is clean."""
    copy = clones.installed(folder)
    (copy / "scripts/test_quick.py").write_text("def test_passes() -> None:\n    pass\n")
    only_seams(copy, "scripts/test_quick.py")
    git(copy, "add", "--all")
    commit(copy, "One quick seam")
    return copy


def timed(command: list[str], where: Path) -> tuple[subprocess.CompletedProcess[str], float]:
    """Runs a command as an agent would, giving how long it took by the machine's clock."""
    started = time.monotonic()
    ran = run(command, where)
    return ran, time.monotonic() - started


def worked(command: list[str], where: Path) -> tuple[subprocess.CompletedProcess[str], float]:
    """Runs a command as an agent would, giving the processor seconds it and all it ran used: what it did, however
    busy the Mac is with other runs."""
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    ran = run(command, where)
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    return ran, after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime


def records(copy: Path) -> list[dict[str, str]]:
    """The shared log of entry commands, each record by its fields' names."""
    shared = Path(git(copy, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
    header, *lines = (shared / "voicewell-entry-commands.tsv").read_text().splitlines()
    return [dict(zip(header.split("\t"), line.split("\t"), strict=True)) for line in lines]


class TestTimingEveryRun:
    def test_every_entry_command_adds_one_record_to_the_log_every_worktree_shares(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = committed_with_one_quick_seam(clones, tmp_path)
        worktree = tmp_path / "another worktree"
        git(copy, "worktree", "add", "--quiet", "-b", "another", str(worktree))
        tree = git(copy, "rev-parse", "HEAD^{tree}").strip()

        passed = run(["scripts/test"], copy)
        refused = run(["scripts/test", "tests/nothing.py"], worktree)
        passed_again = run(["scripts/test"], worktree)

        assert passed.returncode == 0, passed.stdout + passed.stderr
        assert refused.returncode == 2
        assert passed_again.returncode == 0, passed_again.stdout + passed_again.stderr
        first, second, third = records(copy)
        assert (first["command"], first["checkout"], first["tree"], first["outcome"]) == (
            "scripts/test",
            str(copy.resolve()),
            tree,
            "succeeded",
        )
        assert (second["command"], second["checkout"], second["tree"], second["outcome"]) == (
            "scripts/test tests/nothing.py",
            str(worktree.resolve()),
            tree,
            "failed (exit 2)",
        )
        assert (third["checkout"], third["outcome"]) == (str(worktree.resolve()), "already passed on this tree")
        for record in (first, second):
            assert float(record["setup s"]) > 0
            assert float(record["wait s"]) == 0
            assert float(record["run s"]) > 0

    def test_a_run_with_uncommitted_changes_is_logged_against_its_tree_as_changed(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = committed_with_one_quick_seam(clones, tmp_path)
        tree = git(copy, "rev-parse", "HEAD^{tree}").strip()
        (copy / "scripts/test_quick.py").write_text("def test_passes() -> None:\n    assert True\n")

        run(["scripts/test"], copy)

        assert records(copy)[0]["tree"] == f"{tree} with uncommitted changes"


def png_height(picture: Path) -> int:
    """A PNG's height in pixels, as its header says."""
    return int.from_bytes(picture.read_bytes()[20:24], "big")


# The Scene that takes longest to draw alone, by the Harness's own timings.
SLOWEST_SCENE = "Host, session ready"


@dataclass(frozen=True)
class OneSceneDrawn:
    """scripts/shoot of the slowest Scene alone, in a clone of its own: what it said, how long it took by the machine's
    clock, and the Drawing it left."""

    copy: Path
    ran: subprocess.CompletedProcess[str]
    seconds: float

    @property
    def shots(self) -> Path:
        return self.copy / "phone_page/shots"

    @property
    def index(self) -> dict[str, Any]:
        return dict(json.loads((self.shots / "index.json").read_text()))


@pytest.fixture(scope="module")
def one_scene_drawn(clones: Clones, first_check: FirstCheck, tmp_path_factory: pytest.TempPathFactory) -> OneSceneDrawn:
    copy = clones.installed(tmp_path_factory.mktemp("one scene"))
    # Timed alone, not beside the fresh clone's Static checks.
    first_check.running.wait()
    ran, seconds = timed(["scripts/shoot", SLOWEST_SCENE], copy)
    return OneSceneDrawn(copy, ran, seconds)


class TestDrawingSomeScenes:
    def test_one_scene_any_scene_draws_well_under_30_s_for_the_whole_command(
        self, one_scene_drawn: OneSceneDrawn
    ) -> None:
        ran = one_scene_drawn.ran

        assert ran.returncode == 0, ran.stdout + ran.stderr
        assert one_scene_drawn.seconds < 30

    def test_a_drawing_of_some_scenes_draws_only_them_says_so_and_records_no_pass(
        self, one_scene_drawn: OneSceneDrawn
    ) -> None:
        index, copy, ran = one_scene_drawn.index, one_scene_drawn.copy, one_scene_drawn.ran

        assert (index["tree"], index["partial"], index["scenes"]) == (
            git(copy, "rev-parse", "HEAD^{tree}").strip(),
            True,
            [SLOWEST_SCENE],
        )
        assert {entry["scene"] for entry in index["files"]} == {SLOWEST_SCENE, None}
        last = ran.stdout.strip().splitlines()[-1]
        assert SLOWEST_SCENE in last and "passed" in last, ran.stdout
        assert not (passes(copy)).exists()

    def test_every_file_of_a_drawing_is_indexed_under_a_name_the_shell_needs_no_quotes_for(
        self, one_scene_drawn: OneSceneDrawn
    ) -> None:
        shots, index, copy = one_scene_drawn.shots, one_scene_drawn.index, one_scene_drawn.copy

        written = sorted(str(path.relative_to(shots)) for path in shots.rglob("*") if path.is_file())
        assert sorted(entry["file"] for entry in index["files"]) == [name for name in written if name != "index.json"]
        assert all(re.fullmatch(r"([a-z0-9-]+/)?[a-z0-9-]+(\.[a-z]+)+", name) for name in written), written
        listed = run(["sh", "-c", "find phone_page/shots -type f | xargs -n1 file"], copy)
        assert listed.returncode == 0, listed.stderr
        assert len(listed.stdout.splitlines()) == len(written)
        assert "cannot open" not in listed.stdout, listed.stdout
        assert {
            "file": "host-session-ready-opens.filmstrip.png",
            "kind": "Filmstrip",
            "name": f"{SLOWEST_SCENE} -- opens",
            "scene": SLOWEST_SCENE,
            "taps": [],
        } in index["files"]
        tapped = [entry for entry in index["files"] if entry["kind"] == "Shot" and entry["taps"]]
        assert tapped
        assert all(entry["name"].startswith(f"{entry['scene']} -- tap ") for entry in tapped), tapped
        assert index["filmstrips"] == len([name for name in written if name.endswith(".filmstrip.png")])
        assert index["shots"] == len([entry for entry in index["files"] if entry["kind"] == "Shot"])
        assert all(seconds >= 0 for seconds in index["seconds"].values())

    def test_a_contact_sheet_comes_in_pages_short_enough_to_open_whole(self, one_scene_drawn: OneSceneDrawn) -> None:
        shots, index = one_scene_drawn.shots, one_scene_drawn.index

        pages = [entry for entry in index["files"] if entry["kind"] == "contact sheet"]
        assert "in_session, page 2" in [entry["name"] for entry in pages], pages
        assert all(png_height(shots / entry["file"]) <= 4100 for entry in pages), [
            (entry["file"], png_height(shots / entry["file"])) for entry in pages
        ]

    def test_a_page_that_throws_on_a_tap_fails_the_drawing_in_seconds_with_one_error_naming_the_scene_and_taps(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = clones.installed(tmp_path)
        appended(
            copy,
            "phone_page/page/src/page.tsx",
            '\nwindow.addEventListener("click", () => {\n  throw new Error("A tap broke the page");\n});\n',
        )

        ran, seconds = timed(["scripts/shoot", "Host, in session"], copy)

        said = ran.stdout + ran.stderr
        assert ran.returncode == 1, said
        assert "1 failed" in said, said
        assert re.search(r"Host, in session, then tap [^\n]*: the page threw [^\n]*A tap broke the page", said), said
        assert "failed" in ran.stdout.strip().splitlines()[-1], ran.stdout
        assert seconds < 30


def drawn_by_hand(copy: Path, pictures: dict[str, tuple[str, bytes]]) -> None:
    """Leaves a Drawing in the clone of these pictures, each by its file's name, with its readable name and contents."""
    shots = copy / "phone_page/shots"
    files = []
    for file, (name, contents) in pictures.items():
        (shots / file).parent.mkdir(parents=True, exist_ok=True)
        (shots / file).write_bytes(contents)
        files.append({"file": file, "kind": "Shot", "name": name, "scene": "Host at Start", "taps": []})
    (shots / "index.json").write_text(json.dumps({"tree": "made by hand", "partial": True, "files": files}))


def signed_in_to_a_stand_in_github(folder: Path) -> dict[str, str]:
    """The settings under which the clone's `gh` is a stand-in for GitHub's command line, signed in to one repository,
    keeping each picture uploaded to it in `folder/uploads` by its number, which ends its asset's address."""
    (folder / "uploads").mkdir(parents=True)
    (folder / "bin").mkdir()
    (folder / "bin/gh").write_text(
        "#!/usr/bin/env bash\n"
        'if [[ $* == "api repos/{owner}/{repo} --jq .id" ]]; then echo 42; exit; fi\n'
        'if [[ $* != *"https://uploads.github.com/user-attachments/assets?content_type=image%2Fpng&"*"repository_id=42"* ]];'
        " then\n"
        '  echo "gh: Not Found (HTTP 404)" >&2; exit 1\n'
        "fi\n"
        "while [[ $1 != --input ]]; do shift; done\n"
        f'number=$(($(ls "{folder}/uploads" | wc -l) + 1))\n'
        f'cp "$2" "{folder}/uploads/$number"\n'
        'echo "{\\"url\\":\\"https://github.com/user-attachments/assets/$number\\"}"\n'
    )
    (folder / "bin/gh").chmod(0o755)
    return {"PATH": f"{folder / 'bin'}:{os.environ['PATH']}"}


def uploaded(folder: Path) -> dict[str, bytes]:
    """Every picture the stand-in GitHub holds, by its number."""
    return {path.name: path.read_bytes() for path in (folder / "uploads").iterdir()}


class TestPublishingPictures:
    def test_each_picture_named_by_its_file_path_or_name_prints_the_markdown_that_shows_it_by_its_address(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = clones.installed(tmp_path)
        github = signed_in_to_a_stand_in_github(tmp_path / "github")
        drawn_by_hand(
            copy,
            {
                "host-at-start.png": ("Host at Start", b"one picture"),
                "host-at-start-opens.filmstrip.png": ("Host at Start -- opens", b"another picture"),
                "contact-sheets/start-page-1.png": ("start, page 1", b"a third picture"),
                "host-at-start-tap-menu.png": ("Host at [Start] -- tap Menu", b"a fourth picture"),
            },
        )

        ran = run(
            [
                "scripts/shoot",
                "--publish",
                "host-at-start.png",
                "phone_page/shots/host-at-start-opens.filmstrip.png",
                "contact-sheets/start-page-1.png",
                "Host at [Start] -- tap Menu",
            ],
            copy,
            **github,
        )

        assert ran.returncode == 0, ran.stdout + ran.stderr
        at = "https://github.com/user-attachments/assets"
        assert ran.stdout.splitlines() == [
            f"![Host at Start]({at}/1)",
            f"![Host at Start -- opens]({at}/2)",
            f"![start, page 1]({at}/3)",
            f"![Host at \\[Start\\] -- tap Menu]({at}/4)",
        ]
        assert uploaded(tmp_path / "github")["4"] == b"a fourth picture"
        assert git(copy, "status", "--porcelain") == ""

    def test_a_picture_is_uploaded_once_by_its_content_whichever_worktree_publishes_it(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = clones.installed(tmp_path)
        github = signed_in_to_a_stand_in_github(tmp_path / "github")
        drawn_by_hand(
            copy,
            {
                "host-at-start.png": ("Host at Start", b"one picture"),
                "contact-sheets/start-page-1.png": ("start, page 1", b"one picture"),
            },
        )
        other = tmp_path / "other"
        git(copy, "worktree", "add", "--quiet", str(other))
        drawn_by_hand(other, {"menu.png": ("Menu", b"one picture")})

        first = run(["scripts/shoot", "--publish", "host-at-start.png"], copy, **github)
        again = run(["scripts/shoot", "--publish", "contact-sheets/start-page-1.png"], copy, **github)
        elsewhere = run(["scripts/shoot", "--publish", "menu.png"], other, **github)

        at = "https://github.com/user-attachments/assets"
        assert first.stdout.splitlines() == [f"![Host at Start]({at}/1)"], first.stdout + first.stderr
        assert again.stdout.splitlines() == [f"![start, page 1]({at}/1)"], again.stdout + again.stderr
        assert elsewhere.stdout.splitlines() == [f"![Menu]({at}/1)"], elsewhere.stdout + elsewhere.stderr
        assert uploaded(tmp_path / "github") == {"1": b"one picture"}

    def test_a_name_that_isnt_a_picture_in_the_drawings_index_is_refused_naming_it_and_nothing_is_uploaded(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = clones.installed(tmp_path)
        github = signed_in_to_a_stand_in_github(tmp_path / "github")
        drawn_by_hand(
            copy,
            {
                "host-at-start.png": ("Host at Start", b"one picture"),
                "host-at-start-opens.motion.json": ("Host at Start -- opens", b"{}"),
            },
        )

        unknown = run(["scripts/shoot", "--publish", "host-at-start.png", "Host at Start -- tap Menu"], copy, **github)
        report = run(
            ["scripts/shoot", "--publish", "host-at-start.png", "host-at-start-opens.motion.json"], copy, **github
        )

        assert unknown.returncode == 2
        assert "Host at Start -- tap Menu isn't in the Drawing's index, phone_page/shots/index.json" in unknown.stderr
        assert report.returncode == 2
        assert "host-at-start-opens.motion.json isn't a picture" in report.stderr
        assert uploaded(tmp_path / "github") == {}

    def test_an_upload_github_refuses_fails_saying_why_and_is_tried_again_next_time(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = clones.installed(tmp_path)
        github = signed_in_to_a_stand_in_github(tmp_path / "github")
        drawn_by_hand(copy, {"host-at-start.png": ("Host at Start", b"one picture")})
        signed_out = tmp_path / "signed-out"
        signed_out.mkdir()
        (signed_out / "gh").write_text(
            "#!/usr/bin/env bash\necho 'gh: To get started, run: gh auth login' >&2\nexit 4\n"
        )
        (signed_out / "gh").chmod(0o755)

        refused = run(
            ["scripts/shoot", "--publish", "host-at-start.png"], copy, PATH=f"{signed_out}:{os.environ['PATH']}"
        )
        again = run(["scripts/shoot", "--publish", "host-at-start.png"], copy, **github)

        assert refused.returncode != 0
        assert "gh auth login" in refused.stderr
        assert refused.stdout == ""
        assert again.stdout.splitlines() == ["![Host at Start](https://github.com/user-attachments/assets/1)"]


def committed_with_a_quick_drawing(clones: Clones, folder: Path) -> Path:
    """A clone whose drawing test, its Tests' one seam, writes a stand-in Drawing in a second: one Shot, holding the
    tree it drew, and an index naming that tree. Committed, so its checkout is clean."""
    copy = clones.installed(folder)
    (copy / "phone_page/page.drawn.test.ts").write_text(
        'import { execFileSync } from "node:child_process";\n'
        'import { mkdirSync, rmSync, writeFileSync } from "node:fs";\n'
        'import { test } from "vitest";\n\n'
        'test("draws", () => {\n'
        '  const tree = execFileSync("git", ["rev-parse", "HEAD^{tree}"], { encoding: "utf8" }).trim();\n'
        '  rmSync("phone_page/shots", { recursive: true, force: true });\n'
        '  mkdirSync("phone_page/shots", { recursive: true });\n'
        '  writeFileSync("phone_page/shots/a-shot.png", tree);\n'
        "  const files = [{ file: 'a-shot.png', kind: 'Shot', name: 'A Shot', scene: 'A Scene', taps: [] }];\n"
        "  const seconds = { 'waiting for the memory budget': 0 };\n"
        '  writeFileSync("phone_page/shots/index.json", JSON.stringify({ tree, partial: false, seconds, files }));\n'
        "});\n"
    )
    only_seams(copy, "phone_page/page.drawn.test.ts")
    git(copy, "add", "--all")
    commit(copy, "A quick drawing")
    return copy


def passes(copy: Path) -> Path:
    """The results kept by tree, which every worktree shares."""
    return Path(git(copy, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()) / "voicewell-passes"


def drawn(copy: Path) -> dict[str, str]:
    """Every file of the checkout's pictures folder, by its path there, with what it holds."""
    shots = copy / "phone_page/shots"
    return {str(path.relative_to(shots)): path.read_text() for path in shots.rglob("*") if path.is_file()}


class TestDrawingsKeptByTree:
    def test_after_a_cached_pass_of_the_tests_the_pictures_folder_holds_that_trees_drawing(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = committed_with_a_quick_drawing(clones, tmp_path)
        tree = git(copy, "rev-parse", "HEAD^{tree}").strip()
        assert run(["scripts/test"], copy).returncode == 0
        made = drawn(copy)
        shutil.rmtree(copy / "phone_page/shots")
        (copy / "phone_page/shots").mkdir()
        (copy / "phone_page/shots/stale.png").write_text("drawn from other code")

        ran = run(["scripts/test"], copy)

        assert ran.returncode == 0, ran.stdout + ran.stderr
        assert "The Tests already passed on this tree" in ran.stdout
        assert drawn(copy) == made
        assert json.loads(drawn(copy)["index.json"])["tree"] == tree

    def test_a_drawing_made_in_one_worktree_is_restored_in_another_on_the_same_tree(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = committed_with_a_quick_drawing(clones, tmp_path)
        tree = git(copy, "rev-parse", "HEAD^{tree}").strip()
        assert run(["scripts/shoot"], copy).returncode == 0
        other = tmp_path / "other"
        git(copy, "worktree", "add", "--quiet", str(other))

        ran, seconds = worked(["scripts/shoot"], other)

        assert ran.returncode == 0, ran.stdout + ran.stderr
        assert "The Drawing already passed on this tree" in ran.stdout
        assert drawn(other) == drawn(copy)
        assert json.loads(drawn(other)["index.json"])["tree"] == tree
        assert drawn(other)["a-shot.png"] == tree
        assert seconds < 1
        # Publishing draws nothing, so the Drawing's pass never stands in for it.
        refused = run(["scripts/shoot", "--publish", "Not a Shot"], other)
        assert refused.returncode == 2, refused.stdout + refused.stderr

    def test_pruning_removes_old_trees_drawings_with_their_passes(self, tmp_path: Path, clones: Clones) -> None:
        copy = committed_with_a_quick_drawing(clones, tmp_path)
        old = [f"{number:040x}" for number in range(50)]
        for age, tree in enumerate(old):
            (passes(copy) / tree / "The Drawing").mkdir(parents=True)
            (passes(copy) / tree / "The Drawing/index.json").write_text("{}")
            (passes(copy) / tree / "The Tests").touch()
            os.utime(passes(copy) / tree, (1_000_000 + age, 1_000_000 + age))

        assert run(["scripts/test"], copy).returncode == 0

        tree = git(copy, "rev-parse", "HEAD^{tree}").strip()
        assert sorted(path.name for path in passes(copy).iterdir()) == sorted([*old[1:], tree])
        assert (passes(copy) / tree / "The Drawing/index.json").exists()


def committed_with_a_drawing_of(copy: Path, look: list[dict[str, object]], log: Path) -> str:
    """Commits the clone with a drawing test that, in a second, draws each of `look`'s files with its contents, under
    an index naming the tree drawn, and adds that tree to `log`; gives the tree."""
    (copy / "phone_page/look.json").write_text(json.dumps(look))
    (copy / "phone_page/page.drawn.test.ts").write_text(
        'import { execFileSync } from "node:child_process";\n'
        'import { appendFileSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";\n'
        'import { test } from "vitest";\n\n'
        'test("draws", () => {\n'
        '  const tree = execFileSync("git", ["rev-parse", "HEAD^{tree}"], { encoding: "utf8" }).trim();\n'
        '  rmSync("phone_page/shots", { recursive: true, force: true });\n'
        '  mkdirSync("phone_page/shots/contact-sheets", { recursive: true });\n'
        '  const files = JSON.parse(readFileSync("phone_page/look.json", "utf8"));\n'
        "  for (const { file, contents } of files) writeFileSync(`phone_page/shots/${file}`, contents);\n"
        "  const index = files.map(({ contents, ...file }) => file);\n"
        "  const seconds = { 'waiting for the memory budget': 0 };\n"
        '  writeFileSync("phone_page/shots/index.json", JSON.stringify({ tree, partial: false, seconds, files: index }));\n'
        f"  appendFileSync({json.dumps(str(log))}, `${{tree}}\\n`);\n"
        "});\n"
    )
    only_seams(copy, "phone_page/page.drawn.test.ts")
    git(copy, "add", "--all")
    commit(copy, "A quick drawing")
    return git(copy, "rev-parse", "HEAD^{tree}").strip()


def pictured(file: str, kind: str, name: str, contents: str, taps: tuple[str, ...] = ()) -> dict[str, object]:
    """One file of a stand-in Drawing, in the Scene Host at Start."""
    return {
        "file": file,
        "kind": kind,
        "name": name,
        "scene": "Host at Start",
        "taps": list(taps),
        "contents": contents,
    }


class TestComparingDrawings:
    def test_compare_draws_only_the_tree_not_stored_and_shows_each_changed_picture_before_and_after(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = clones.installed(tmp_path)
        github = signed_in_to_a_stand_in_github(tmp_path / "github")
        log = tmp_path / "drawn.log"
        before = committed_with_a_drawing_of(
            copy,
            [
                pictured("host-at-start.png", "Shot", "Host at Start", "calm"),
                pictured("host-at-start-opens.filmstrip.png", "Filmstrip", "Host at Start -- opens", "sliding"),
                pictured("guest-joins.png", "Shot", "Guest joins", "waiting"),
                pictured("contact-sheets/start-page-1.png", "contact sheet", "start, page 1", "sheet"),
                pictured("host-at-start-opens.motion.json", "Motion report", "Host at Start -- opens", "{}"),
            ],
            log,
        )
        git(copy, "branch", "before")
        after = committed_with_a_drawing_of(
            copy,
            [
                pictured("host-at-start.png", "Shot", "Host at Start", "calm"),
                pictured("host-at-start-opens.filmstrip.png", "Filmstrip", "Host at Start -- opens", "sliding-fast"),
                pictured("menu-open.png", "Shot", "Menu open", "listing", taps=("Menu",)),
                pictured("contact-sheets/start-page-1.png", "contact sheet", "start, page 1", "another-sheet"),
                pictured("host-at-start-opens.motion.json", "Motion report", "Host at Start -- opens", "{ }"),
            ],
            log,
        )
        assert run(["scripts/shoot"], copy).returncode == 0

        compared = run(["scripts/shoot", "--compare", "before"], copy, **github)
        again = run(["scripts/shoot", "--compare", "before"], copy, **github)

        assert compared.returncode == 0, compared.stdout + compared.stderr
        at = "https://github.com/user-attachments/assets"
        assert compared.stdout == (
            "3 Shots and Filmstrips changed from before to this tree.\n"
            "\n"
            "#### Guest joins\n"
            "\n"
            "Shot of Host at Start\n"
            "\n"
            "| Before | After |\n"
            "| --- | --- |\n"
            f"| ![Guest joins]({at}/1) | none |\n"
            "\n"
            "#### Host at Start -- opens\n"
            "\n"
            "Filmstrip of Host at Start\n"
            "\n"
            "| Before | After |\n"
            "| --- | --- |\n"
            f"| ![Host at Start -- opens]({at}/2) | ![Host at Start -- opens]({at}/3) |\n"
            "\n"
            "#### Menu open\n"
            "\n"
            "Shot of Host at Start, after tapping Menu\n"
            "\n"
            "| Before | After |\n"
            "| --- | --- |\n"
            f"| none | ![Menu open]({at}/4) |\n"
        )
        assert again.returncode == 0, again.stdout + again.stderr
        assert again.stdout == compared.stdout
        # This tree was drawn and stored by its own shoot; compare drew only the one before, once.
        assert log.read_text().split() == [after, before]
        assert json.loads(drawn(copy)["index.json"])["tree"] == after
        assert git(copy, "worktree", "list").count("\n") == 1


def asked_of_claude(copy: Path, command: str) -> subprocess.CompletedProcess[str]:
    """What the project's Claude settings do as an agent asks to run this shell command in the clone: each hook run
    before a shell command, its outcome the last refusing one's, or the last one's."""
    settings = json.loads((copy / ".claude/settings.json").read_text())
    hooks = [
        hook["command"]
        for matched in settings["hooks"]["PreToolUse"]
        if re.fullmatch(matched["matcher"], "Bash")
        for hook in matched["hooks"]
    ]
    asked = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(copy)})
    ran = None
    for hook in hooks:
        ran = subprocess.run(
            ["bash", "-c", hook],
            cwd=copy,
            input=asked,
            env=as_an_agent(CLAUDE_PROJECT_DIR=str(copy)),
            capture_output=True,
            text=True,
            check=False,
        )
        if ran.returncode != 0:
            break
    assert ran is not None, "no hook runs before a shell command"
    return ran


def with_one_of_two_shots_published(clones: Clones, folder: Path) -> Path:
    """A clone whose Drawing holds two Shots, host-at-start.png and host-at-start-tap-menu.png, of which only the first
    is published, at https://github.com/user-attachments/assets/1."""
    copy = clones.installed(folder)
    drawn_by_hand(
        copy,
        {
            "host-at-start.png": ("Host at Start", b"one picture"),
            "host-at-start-tap-menu.png": ("Host at Start -- tap Menu", b"another picture"),
        },
    )
    published = run(
        ["scripts/shoot", "--publish", "host-at-start.png"], copy, **signed_in_to_a_stand_in_github(folder / "github")
    )
    assert published.returncode == 0, published.stdout + published.stderr
    return copy


class TestShowingPictures:
    def test_an_issue_or_pr_citing_a_local_picture_it_doesnt_show_is_refused_saying_how_to_publish_it(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = with_one_of_two_shots_published(clones, tmp_path)
        (copy / "body.md").write_text(
            "The menu covers the notch: see\n/Users/someone/shots/contact-sheets/start-page-1.png\n"
        )

        for command in (
            'gh issue create --title "Menu" --body "See phone_page/shots/host-at-start-tap-menu.png"',
            "gh pr comment 12 --body-file body.md",
            "gh issue edit 7 -F body.md",
            "gh pr create --title Menu --body \"$(cat <<'EOF'\nThe Shot, host-at-start-tap-menu.png, covers the notch.\nEOF\n)\"",
            'gh issue comment 7 --body "host-at-start.png ![Host at Start](https://github.com/user-attachments/assets/1)'
            ' and host-at-start-tap-menu.png"',
            'gh pr comment 12 --attach phone_page/shots/host-at-start.png --body "host-at-start-tap-menu.png jumps"',
            "gh api repos/o/r/issues/7/comments -f body='See phone_page/shots/host-at-start.png'",
            "gh api -X PATCH repos/o/r/issues/comments/9 -F body=@body.md",
            'gh api graphql -f query=\'mutation { addComment(input: {subjectId: "I_1", body: "host-at-start.png"})'
            " { clientMutationId } }'",
        ):
            ran = asked_of_claude(copy, command)

            assert ran.returncode == 2, command
            assert "scripts/shoot --publish" in ran.stderr, command

    def test_an_issue_or_pr_showing_each_picture_it_cites_or_citing_none_passes(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = with_one_of_two_shots_published(clones, tmp_path)
        (copy / "body.md").write_text(
            "phone_page/shots/host-at-start.png: the menu covers the notch.\n\n"
            "![Host at Start](https://github.com/user-attachments/assets/1)\n"
        )

        for command in (
            'gh issue create --title "Menu" --body "The menu covers the notch."',
            "gh pr comment 12 --body-file body.md",
            'gh issue edit 7 --body "phone_page/shots/host-at-start.png: '
            '![Host at Start](https://github.com/user-attachments/assets/1)"',
            'gh pr edit 12 --body "<img alt=menu src=\\"https://github.com/user-attachments/assets/1\\"> of host-at-start.png"',
            'gh issue comment 7 --attach "phone_page/shots/host-at-start-tap-menu.png#Host at Start -- tap Menu"'
            ' --body "host-at-start-tap-menu.png covers the notch."',
            "gh api repos/o/r/issues/7/comments -f body='host-at-start.png: "
            "![Host at Start](https://github.com/user-attachments/assets/1)'",
            "gh api -X POST 'https://uploads.github.com/user-attachments/assets?content_type=image%2Fpng"
            "&name=host-at-start-tap-menu.png&repository_id=1' --input phone_page/shots/host-at-start-tap-menu.png",
            "ls phone_page/shots/host-at-start.png",
            "gh issue view 7",
            'gh pr comment 5 --body "Updated favicon.svg and the apple-touch-icon.png link"',
        ):
            ran = asked_of_claude(copy, command)

            assert ran.returncode == 0, command + ran.stderr


class TestFinishedWorkIsNotRedone:
    def test_a_pass_recorded_in_one_worktree_counts_in_another_in_under_a_second(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = committed_with_one_quick_seam(clones, tmp_path)
        assert run(["scripts/test"], copy).returncode == 0
        other = tmp_path / "other"
        git(copy, "worktree", "add", "--quiet", str(other))

        ran, seconds = worked(["scripts/test"], other)

        assert ran.returncode == 0, ran.stdout + ran.stderr
        assert "The Tests already passed on this tree" in ran.stdout
        assert "Each seam:" not in ran.stdout
        assert seconds < 1

    def test_a_tree_with_any_file_changed_even_a_lock_file_runs_everything_again(
        self, tmp_path: Path, clones: Clones
    ) -> None:
        copy = committed_with_one_quick_seam(clones, tmp_path)
        assert run(["scripts/test"], copy).returncode == 0
        with (copy / "package-lock.json").open("a") as lock:
            lock.write("\n")
        git(copy, "add", "--all")
        commit(copy, "The lock file, changed")

        ran = run(["scripts/test"], copy)

        assert ran.returncode == 0, ran.stdout + ran.stderr
        assert "already passed" not in ran.stdout
        assert "passed  scripts/test_quick.py" in ran.stdout

    def test_a_checkout_with_uncommitted_changes_always_runs_in_full(self, tmp_path: Path, clones: Clones) -> None:
        copy = committed_with_one_quick_seam(clones, tmp_path)
        (copy / "notes.txt").write_text("Not committed.\n")
        assert run(["scripts/test"], copy).returncode == 0

        ran = run(["scripts/test"], copy)

        assert ran.returncode == 0, ran.stdout + ran.stderr
        assert "already passed" not in ran.stdout
        assert "passed  scripts/test_quick.py" in ran.stdout

    def test_a_tree_that_passed_the_static_checks_passes_again_in_under_a_second_checked_or_pushed(
        self, first_check: FirstCheck
    ) -> None:
        first = first_check.ran()
        assert first.returncode == 0, first.stdout + first.stderr

        again, seconds = worked(["scripts/check"], first_check.copy)
        pushed, push_seconds = worked(["git", "push", "origin", "work"], first_check.copy)

        assert again.returncode == 0, again.stdout + again.stderr
        assert "The Static checks already passed on this tree" in again.stdout
        assert seconds < 1
        assert pushed.returncode == 0, pushed.stdout + pushed.stderr
        assert "The Static checks already passed on this tree" in pushed.stdout + pushed.stderr
        assert push_seconds < 1


def without_gh(folder: Path) -> str:
    """This test's PATH, but with every folder holding gh stood in for by `folder`, linking all else that one held."""
    folder.mkdir(parents=True)
    path = []
    for each in os.environ["PATH"].split(os.pathsep):
        holder = Path(each)
        if not (holder / "gh").exists():
            path.append(each)
            continue
        for tool in holder.iterdir():
            if tool.name != "gh" and not (folder / tool.name).exists():
                (folder / tool.name).symlink_to(tool)
        path.append(str(folder))
    return os.pathsep.join(path)


class TestSettingUp:
    def test_a_linked_node_modules_is_refused_and_left_as_it_was(self, tmp_path: Path, clones: Clones) -> None:
        copy = clones.fresh(tmp_path)
        elsewhere = tmp_path / "another checkout's node_modules"
        elsewhere.mkdir()
        (elsewhere / "kept").write_text("")
        (copy / "node_modules").symlink_to(elsewhere)

        for command in (["scripts/check"], ["scripts/test"], ["scripts/shoot"]):
            ran = run(command, copy)

            assert ran.returncode == 1
            assert "every checkout owns its own libraries" in ran.stderr
        assert [path.name for path in elsewhere.iterdir()] == ["kept"]

    def test_a_missing_uv_is_reported_with_its_one_fix(self, tmp_path: Path, clones: Clones) -> None:
        copy = clones.fresh(tmp_path)

        ran = run(["scripts/check"], copy, PATH="/usr/bin:/bin")

        assert ran.returncode == 1
        assert "uv is missing: run scripts/set-up" in ran.stderr

    def test_a_missing_webkit_is_reported_with_its_one_fix(self, tmp_path: Path, clones: Clones) -> None:
        copy = clones.installed(tmp_path)

        ran = run(["scripts/shoot"], copy, PLAYWRIGHT_BROWSERS_PATH=str(tmp_path / "no browsers"))

        assert ran.returncode == 1
        assert "WebKit is missing: run scripts/set-up" in ran.stderr

    def test_a_missing_gh_is_reported_with_its_one_fix(self, tmp_path: Path, clones: Clones) -> None:
        copy = clones.installed(tmp_path / "clone")
        drawn_by_hand(copy, {"host-at-start.png": ("Host at Start", b"one picture")})

        ran = run(["scripts/shoot", "--publish", "host-at-start.png"], copy, PATH=without_gh(tmp_path / "bin"))

        assert ran.returncode == 1
        assert "gh, GitHub's command line, is missing: run scripts/set-up" in ran.stderr

    def test_a_fresh_clone_installs_its_libraries_and_runs_the_tests(self, tmp_path: Path, clones: Clones) -> None:
        copy = clones.fresh(tmp_path)
        (copy / "scripts/test_quick.py").write_text("def test_passes() -> None:\n    pass\n")
        only_seams(copy, "scripts/test_quick.py", "phone_page/page.test.ts")

        ran = run(["scripts/test"], copy)

        assert ran.returncode == 0, ran.stdout + ran.stderr
        assert "passed  scripts/test_quick.py" in ran.stdout
        assert "passed  phone_page/page.test.ts" in ran.stdout

    def test_a_fresh_clone_installs_its_libraries_and_runs_the_static_checks(self, first_check: FirstCheck) -> None:
        ran = first_check.ran()

        assert ran.returncode == 0, ran.stdout + ran.stderr
        assert "✅ the Phone page's types" in ran.stdout
