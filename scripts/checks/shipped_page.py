import subprocess
import sys

from checkout import ROOT

from voicewell.faked_voicewell.served import GOOGLES_SCRIPT

_BUILT = ROOT / "phone_page/dist"
_PLAIN_PAGES = (_BUILT / "about/index.html", _BUILT / "about/terms/index.html")
_FAKES = ROOT / "src/voicewell/faked_voicewell"
_MARKS = (b"/faked/", b"a fake Google", b"createOscillator")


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
            f"{page.relative_to(ROOT)} runs a script, so it may not open for everyone"
            for page in _PLAIN_PAGES
            if b"<script" in built[page]
        ),
        *([] if any(GOOGLES_SCRIPT in text for text in built.values()) else ["nothing built loads Google's script"]),
    ]


if __name__ == "__main__":
    subprocess.run([ROOT / "scripts/build-phone-page"], check=True)
    found = _breaches()
    print("\n".join(found))
    sys.exit(1 if found else 0)
