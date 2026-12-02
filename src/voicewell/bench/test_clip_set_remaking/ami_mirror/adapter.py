"""AMI's mirror port's adapter: AMI's own download site."""

import asyncio
import shutil
import urllib.error
import urllib.request
from pathlib import Path

from voicewell.clock import Clock

# Where AMI serves each meeting's audio, `<meeting>/audio/<file>`.
AMI_MIRROR = "https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus"
# AMI's site turns some asks away while it is busy (HTTP 503), seen twice while fetching the Source meetings for #71;
# each such ask is tried again after this many seconds, up to this many times in all.
BUSY_WAIT_SECONDS = 30.0
TRIES = 5
BUSY = 503


class AmiDownloadSite:
    """Keeps the AmiMirror's promise from AMI's download site, waiting on `clock` while the site is busy."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock

    def fetch(self, meeting: str, file_name: str, to: Path) -> None:
        partial_file = to.with_name(f"{to.name}.part")
        for tried in range(1, TRIES + 1):
            try:
                with urllib.request.urlopen(f"{AMI_MIRROR}/{meeting}/audio/{file_name}") as response:
                    with partial_file.open("wb") as out:
                        shutil.copyfileobj(response, out)
                break
            except urllib.error.HTTPError as refused:
                if refused.code != BUSY or tried == TRIES:
                    raise
                asyncio.run(self._clock.sleep(BUSY_WAIT_SECONDS))
        partial_file.rename(to)
