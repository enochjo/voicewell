"""AMI's download site, where remaking a Test clip set fetches Source meetings it lacks. Nothing tested fetches, so it has no fake."""

import asyncio
import shutil
import urllib.error
import urllib.request
from pathlib import Path

from voicewell.clock import Clock

AMI_MIRROR = "https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus"
# AMI's site answered 503 while busy, twice while fetching the Source meetings for #71.
BUSY_WAIT_SECONDS = 30.0
TRIES = 5
BUSY = 503


class AmiDownloadSite:
    def __init__(self, clock: Clock) -> None:
        self._clock = clock

    def fetch(self, meeting: str, file_name: str, to: Path) -> None:
        """Puts `meeting`'s audio file `file_name`, such as "IS1001b.Headset-0.wav", at `to`, which holds either the
        whole file or nothing, even when fetching fails partway."""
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
