"""Keeps the Phone page's copy of the Phone link's browser half generated from the Phone link: `write` or `check`."""

from generated import ROOT, keep_generated, typescript_file

from voicewell.shared.phone_link.browser_half import browser_half

DEFINED_BY = "what the Phone link generates"

if __name__ == "__main__":
    keep_generated(
        ROOT / "phone_page/page/src/world/phone_link.ts",
        typescript_file(browser_half(), "voicewell.shared.phone_link", DEFINED_BY),
        DEFINED_BY,
    )
