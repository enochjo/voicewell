"""What every entry command does first, run in a throwaway checkout."""

from pathlib import Path
from shutil import rmtree

from throwaway_checkout import throwaway_checkout


class TestInstallingLibraries:
    def test_a_linked_node_modules_is_refused_and_left_as_it_was(self, tmp_path: Path) -> None:
        checkout = throwaway_checkout(tmp_path)
        elsewhere = tmp_path / "another checkout's node_modules"
        elsewhere.mkdir()
        (elsewhere / "kept").write_text("")
        rmtree(checkout.path / "node_modules")
        (checkout.path / "node_modules").symlink_to(elsewhere)

        for command in ("scripts/check", "scripts/test", "scripts/shoot"):
            ran = checkout.run(command)

            assert ran.returncode == 1, command
            assert "every checkout owns its own libraries" in ran.stderr, command
        assert [path.name for path in elsewhere.iterdir()] == ["kept"]
