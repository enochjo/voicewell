"""How a stretch of a Phone's Recording is laid out on its audio connection (ADR 111)."""

import struct
from array import array
from dataclasses import dataclass
from typing import ClassVar


@dataclass(frozen=True)
class AudioFrame:
    """One stretch of a Phone's Recording, sent on its audio connection after TappedToRecord, in the order heard.

    Its first sample's number counts its place within the Recording, counting from 0 at the tap, so the next stretch's
    is this one's plus its length. Its `samples` are at the Recording's rate, one channel, each a whole number from
    -32768 to 32767, the mic's full scale being 32768; a sample the mic hears past its full scale is sent as the nearer
    of those two, never wrapped round. It is sent as one binary message: its first sample's number in 4 bytes, then
    each sample in 2, every number little-endian, whatever the machine.
    """

    first_sample: int
    samples: array[int]

    # How it is laid out as sent, and from that, the mic's full scale and the least and most a sample is sent as.
    NUMBER: ClassVar[struct.Struct] = struct.Struct("<I")
    SAMPLE: ClassVar[struct.Struct] = struct.Struct("<h")
    FULL_SCALE: ClassVar[int] = 1 << (8 * SAMPLE.size - 1)
    LEAST: ClassVar[int] = -FULL_SCALE
    MOST: ClassVar[int] = FULL_SCALE - 1

    def written(self) -> bytes:
        """This stretch as a Phone sends it, one binary message, which `read` reads back as the same stretch."""
        return self.NUMBER.pack(self.first_sample) + self._samples_laid_out(len(self.samples)).pack(*self.samples)

    @classmethod
    def read(cls, data: bytes) -> "AudioFrame":
        """The stretch a Phone sent as `data`, one binary message."""
        (first_sample,) = cls.NUMBER.unpack_from(data)
        samples = cls._samples_laid_out((len(data) - cls.NUMBER.size) // cls.SAMPLE.size)
        return cls(first_sample, array("h", samples.unpack(data[cls.NUMBER.size :])))

    @classmethod
    def _samples_laid_out(cls, count: int) -> struct.Struct:
        return struct.Struct(f"<{count}{cls.SAMPLE.format.removeprefix('<')}")
