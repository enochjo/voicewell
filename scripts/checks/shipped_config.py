import sys

from checkout import ROOT

from voicewell.front_desk.credits.tabs import PRICES
from voicewell.session.config import SHIPPED_CONFIG, ConfigProblems, shipped_config

if __name__ == "__main__":
    try:
        config = shipped_config()
    except ConfigProblems as problems:
        sys.exit(problems.said(f"The shipped Config, {SHIPPED_CONFIG.relative_to(ROOT)},"))
    if (model := config.captions.model) != next(iter(PRICES)):
        sys.exit(
            f"{model}, which the shipped Config writes captions with, isn't the first priced in front_desk/credits/tabs.py"
        )
