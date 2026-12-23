"""Checks that a session can play the shipped Config, which it would find out only once its GPU is rented. Exits 1,
naming each entry that is wrong."""

import sys

from checkout import ROOT

from voicewell.session.config import SHIPPED_CONFIG, ConfigProblems, shipped_config
from voicewell.session.transcript import Dials

if __name__ == "__main__":
    try:
        Dials.of(shipped_config())
    except ConfigProblems as problems:
        sys.exit(problems.said(f"The shipped Config, {SHIPPED_CONFIG.relative_to(ROOT)},"))
