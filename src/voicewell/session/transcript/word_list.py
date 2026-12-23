"""English's word list, one pinned file kept on each machine and fetched the first time it is needed. It uses only the
standard library, so GitHub can run it as a program with nothing installed: alone, it says how GitHub's cache finds the
list; with `fetch`, it fetches it."""

import gzip
import hashlib
import os
import sys
import tempfile
from pathlib import Path
from urllib.request import urlopen  # noqa: TID251 - an install step, not the app: fetches one pinned file once, checked by its hash

__all__ = ["WORD_LIST_NAME", "word_list_file"]

# LibriSpeech's 3-gram list pruned at 1e-7 (#518), public domain, so paid use is allowed
# (docs/research/word-statistics-decoder-facts.md). Changing it is a change to the code, not a setting.
WORD_LIST_NAME = "librispeech-3-gram"
URL = "https://www.openslr.org/resources/11/3-gram.pruned.1e-7.arpa.gz"
SHA256 = "71dd880667cb6ea3942bb1982988c91fb1208839a21911eeec7e31c857c4bdfb"
# Where a machine keeps word lists. GitHub's cache finds what it holds by this exact text.
KEPT = "~/.cache/voicewell/word-list-*.arpa"
# How long fetching may wait for the next part, in seconds. An unmeasured starting value.
WAIT_SECONDS = 120


def word_list_file() -> Path:
    """The file holding the pinned word list, lowercased as the speech model spells. Raises if it must be fetched and
    can't be."""
    kept = Path(KEPT.replace("*", SHA256[:16])).expanduser()
    if not kept.exists():
        kept.parent.mkdir(parents=True, exist_ok=True)
        with urlopen(URL, timeout=WAIT_SECONDS) as fetched:
            packed = fetched.read()
        if hashlib.sha256(packed).hexdigest() != SHA256:
            raise RuntimeError(f"{URL} sent a file that is not the pinned word list, so nothing was kept")
        # Written whole under another name first, so programs fetching at once never read a part.
        with tempfile.NamedTemporaryFile("wb", dir=kept.parent, delete=False) as written:
            written.write(gzip.decompress(packed).lower())
        os.replace(written.name, kept)
    return kept


if __name__ == "__main__":
    if sys.argv[1:] == ["fetch"]:
        word_list_file()
    else:
        print(f"path={KEPT}\nkey=word-list-{SHA256}")
