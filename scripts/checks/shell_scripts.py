"""Runs shellcheck on every shell script git keeps, saying what it says, and exits as it does."""

import subprocess
import sys

from checkout import ROOT, is_shell_script, kept_files

if __name__ == "__main__":
    # From the root, where the scripts' `# shellcheck source=` paths start.
    scripts = [path for path in kept_files() if is_shell_script(path)]
    sys.exit(subprocess.run(["shellcheck", "--external-sources", *scripts], cwd=ROOT, check=False).returncode)
