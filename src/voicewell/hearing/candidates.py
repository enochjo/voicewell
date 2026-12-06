"""Candidate builds (spec #531, part 4): ways of hearing the Bench can record and replay beside today's, each a switch
in the hearing settings, so a candidate is measured before it is adopted (ADR 141, ADR 144). A session hears as today's
build, TODAY; the Bench alone hears as another."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Candidate:
    """A build of hearing, known by its `name`: the Omnilingual CTC `speech_model` by its size, as "3B"; how many
    `times_heard` each moment is heard, which sets the beat from the 4 s window; the GPU memory, in GB, a Card
    needs to hold it with a full Shared trip, `memory_gb`; and whether Listening is `separating` two voices where the
    Diarizer hears two people at once, before the speech model hears them (spec #531, part 5)."""

    name: str
    speech_model: str
    times_heard: int
    memory_gb: int
    separating: bool = False


# Today's build: the 3B at half precision on a 16 GB Card, heard every 2 s (ADR 121).
TODAY = Candidate("today", "3B", 2, 16)
# The candidates of spec #531, in the order one rental records them; the 7B needs a 24 GB Card
# (docs/research/ctc-size-and-precision.md on branch research/ctc-size-and-precision).
CANDIDATES = {
    candidate.name: candidate
    for candidate in (
        TODAY,
        Candidate("7b-half", "7B", 2, 24),
        Candidate("beat-0.5s", "3B", 8, 16),
        Candidate("separation", "3B", 2, 16, separating=True),
        Candidate("beat-1s", "3B", 4, 16),
        Candidate("1b-half", "1B", 2, 16),
    )
}
