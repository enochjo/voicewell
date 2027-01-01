import re
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

from checkout import ROOT

from voicewell.faked_voicewell.served import GOOGLES_SCRIPT
from voicewell.front_desk.website.asks import NOT_FOR_SALE, NOT_PAID, PAID, SIGNED_OUT, STRIPE_UNREACHED

_BUILT = ROOT / "phone_page/dist"
_PRIVACY_PAGE = _BUILT / "about/index.html"
_LED_TO_WHILE_BUYING = frozenset({PAID, NOT_PAID, SIGNED_OUT, NOT_FOR_SALE, STRIPE_UNREACHED})
_FAKES = ROOT / "src/voicewell/faked_voicewell"
_MARKS = (b"/faked/", b"a fake Google", b"createMediaStreamDestination")


def _breaches() -> list[str]:
    built = {path: path.read_bytes() for path in _BUILT.rglob("*") if path.is_file()}
    fakes = b"".join(path.read_bytes() for path in _FAKES.iterdir() if path.is_file())
    return [
        *(
            f"{path.relative_to(ROOT)} holds {mark!r}"
            for path, text in built.items()
            for mark in _MARKS
            if mark in text
        ),
        *(f"no fake has {mark!r} any more, so this check looks for nothing" for mark in _MARKS if mark not in fakes),
        *(
            ["the privacy page runs a script, so it may not open for everyone"]
            if b"<script" in built[_PRIVACY_PAGE]
            else []
        ),
        *(
            f"the Front desk and the page for buying don't both have {part}"
            for part in sorted(_LED_TO_WHILE_BUYING ^ _parts_for_buying(built))
        ),
        *([] if any(GOOGLES_SCRIPT in text for text in built.values()) else ["nothing built loads Google's script"]),
    ]


def _parts_for_buying(built: Mapping[Path, bytes]) -> set[str]:
    page = built[_BUILT / "buying/index.html"].decode()
    return {f"/buying/#{part}" for part in re.findall(r'<section id="([^"]+)"', page)}


if __name__ == "__main__":
    subprocess.run([ROOT / "scripts/build-phone-page"], check=True)
    found = _breaches()
    print("\n".join(found))
    sys.exit(1 if found else 0)
