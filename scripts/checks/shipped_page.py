"""Checks that the built Phone page signs in with the real Google, and holds none of the fakes the faked Voicewell puts in it
as it serves it. Prints what is wrong, and exits 1 if anything is."""

import sys

from checkout import ROOT

from voicewell.on_the_mac.served import GOOGLES_SCRIPT

BUILT = ROOT / "phone_page/dist"
FAKES = ROOT / "src/voicewell/on_the_mac"
# What gives each fake away: its address, the fake Google's button and the fake mic's sound.
MARKS = (b"/faked/", b"a fake Google", b"createOscillator")


def breaches() -> list[str]:
    built = {path: path.read_bytes() for path in BUILT.rglob("*") if path.is_file()}
    fakes = b"".join(path.read_bytes() for path in FAKES.iterdir() if path.is_file())
    return [
        *(f"{path.relative_to(ROOT)} holds {mark!r}" for path, text in built.items() for mark in MARKS if mark in text),
        *(f"no fake has {mark!r} any more, so this check looks for nothing" for mark in MARKS if mark not in fakes),
        *([] if any(GOOGLES_SCRIPT in text for text in built.values()) else ["nothing built loads Google's script"]),
    ]


if __name__ == "__main__":
    found = breaches()
    print("\n".join(found))
    sys.exit(1 if found else 0)
