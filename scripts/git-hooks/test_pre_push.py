"""The push gate, by pushing from a throwaway checkout to the remote beside it."""

from pathlib import Path

from throwaway_checkout import throwaway_checkout


class TestPushing:
    def test_a_branch_sharing_no_history_with_the_remote_is_explained_and_checked_in_full(self, tmp_path: Path) -> None:
        checkout = throwaway_checkout(tmp_path)
        checkout.git("checkout", "--quiet", "--orphan", "lonely")
        # Stands in for the Static checks, which this test doesn't run, saying that they were asked to run.
        checkout.write("scripts/check", "#!/usr/bin/env bash\necho 'The Static checks ran.'\n")
        checkout.commit("Alone")

        pushed = checkout.run("git", "push", "origin", "lonely")

        said = pushed.stdout + pushed.stderr
        assert pushed.returncode == 0, said
        assert "this branch shares no history with the remote" in said
        assert "The Static checks ran." in said
