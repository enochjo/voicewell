"""The Phone recorder's duties, stated once for both halves of the Phone link."""

from dataclasses import dataclass

from voicewell.phone_link.messages import TappedToRecord, TimingCheck, TimingCheckAnswered


@dataclass(frozen=True)
class PhoneRecorder:
    """A Phone recorder held to its duties on its Phone's audio connection, the same at both ends: the tap is sent
    first; its samples are numbered from 0 at the tap and run on without a gap; and a timing check is answered at once
    with its own number."""

    # The number its next stretch's first sample is sent with.
    next_sample: int

    @classmethod
    def tap_to_record(cls, rate: float, at: float) -> tuple["PhoneRecorder", TappedToRecord]:
        """The person tapped to record, and the Phone's mic records at `rate` from when its own clock read `at`: its
        Phone recorder, which numbers its first sample 0, and what the Phone sends first."""
        return cls(0), TappedToRecord(rate, at)

    def heard(self, count: int) -> tuple["PhoneRecorder", int]:
        """The mic heard `count` samples, the next stretch since the last: the Phone recorder after it, and the number
        the stretch is sent with, on from the last."""
        return PhoneRecorder(self.next_sample + count), self.next_sample

    @staticmethod
    def answer_timing_check(check: TimingCheck, at: float) -> TimingCheckAnswered:
        """The answer to `check`, sent as soon as it arrived, when the Phone's own clock read `at`."""
        return TimingCheckAnswered(check.number, at)
