"""The Tests' runner, as scripts/test runs it in a throwaway checkout."""

from pathlib import Path

from throwaway_checkout import throwaway_checkout


class TestReportingEachSeam:
    def test_a_failing_seam_fails_the_tests_without_stopping_the_later_seams(self, tmp_path: Path) -> None:
        checkout = throwaway_checkout(tmp_path)
        checkout.write("scripts/test_broken.py", "def test_breaks() -> None:\n    assert False\n")
        checkout.write("scripts/test_later.py", "def test_passes() -> None:\n    pass\n")
        checkout.keep_only_seams("scripts/test_broken.py", "scripts/test_later.py")

        ran = checkout.run("scripts/test")

        assert ran.returncode == 1, ran.stdout + ran.stderr
        assert "failed  scripts/test_broken.py" in ran.stdout
        assert "passed  scripts/test_later.py" in ran.stdout


class TestNamingSeams:
    def test_naming_a_file_that_is_no_seam_is_refused_rather_than_passing_with_none_run(self, tmp_path: Path) -> None:
        checkout = throwaway_checkout(tmp_path)

        ran = checkout.run("scripts/test", "scripts/test_nothing.py")

        assert ran.returncode == 2
        assert "scripts/test_nothing.py is no test seam" in ran.stderr
        assert "phone_page/page.test.ts" in ran.stderr
