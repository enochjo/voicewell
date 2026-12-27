import operator
import re
import sys

from checkout import ROOT, kept_files

from voicewell.front_desk.credits.tabs import PRICES
from voicewell.session.config import SHIPPED_CONFIG, ConfigProblems, shipped_config

_ENTRY_READ = re.compile(r"shipped_config\(\)\.([\w.]+)")

if __name__ == "__main__":
    try:
        config = shipped_config()
    except ConfigProblems as problems:
        sys.exit(problems.said(f"The shipped Config, {SHIPPED_CONFIG.relative_to(ROOT)},"))
    if (model := config.captions.model) != next(iter(PRICES)):
        sys.exit(
            f"{model}, which the shipped Config writes captions with, isn't the first priced in front_desk/credits/tabs.py"
        )
    for path in (path for path in kept_files() if path.startswith("scripts/")):
        for entry in _ENTRY_READ.findall((ROOT / path).read_text()):
            try:
                operator.attrgetter(entry)(config)
            except AttributeError:
                sys.exit(f"{path} reads {entry}, which the Config doesn't hold")
