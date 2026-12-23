"""Candidate models: ways of hearing the Benchmark can store and replay beside today's, each a switch in the hearing
settings, so a candidate is measured before it is adopted. A session hears as today's build, TODAY; the Benchmark alone
hears as another."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Candidate:
    """A build of hearing, known by its `name`: its `speech_model` by size, as "3B"; how many `times_heard` each moment
    is heard, which sets the beat; and the GPU memory, in GB, a Card needs to hold it with a full Shared trip."""

    name: str
    speech_model: str
    times_heard: int
    memory_gb: int


# Today's build: the 3B at half precision on a 16 GB Card, heard every 2 s.
TODAY = Candidate("today", "3B", 2, 16)
# The candidates to measure; the 7B needs a 24 GB Card (docs/research/ctc-size-and-precision.md on branch
# research/ctc-size-and-precision).
CANDIDATES = {
    candidate.name: candidate
    for candidate in (
        TODAY,
        Candidate("7b-half", "7B", 2, 24),
        Candidate("beat-0.5s", "3B", 8, 16),
        Candidate("beat-1s", "3B", 4, 16),
        Candidate("1b-half", "1B", 2, 16),
    )
}
