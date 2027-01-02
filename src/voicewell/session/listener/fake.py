import asyncio
import functools
import math
import sys
import zlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from weakref import WeakSet

import numpy as np
import numpy.typing as npt
import torch

from voicewell.session.ids import AudioKey, PhraseId
from voicewell.session.listener import (
    RATE,
    DiarizerStep,
    HeardAs,
    HeardLive,
    RecordingId,
    RememberedWhileHeld,
    Streaming,
    Stretch,
    as_heard,
    spelled_as,
)
from voicewell.session.messages import Part, Words, sure
from voicewell.shared.languages import SPEAKABLE, SpokenLanguage, may_be_heard

_WORD_SECONDS = 0.5
_BETWEEN_WORDS_SECONDS = 0.04
_SOFTER = 0.1
_INTO_A_WORD = 0.25
_TELLS_A_WORD = 0.5
_HALF_A_SAMPLE = 0.5 / RATE
_SOUND = 0.01
_REAL_SPEAKERS = 8
_SOUND_RATE = 48_000
_WAY_NUMBERS = 400
_EVERYONE_SHARE = 0.15
_PERSON_SHARE = 0.6
_STRETCH_SHARE = 0.25
_MISFIT_PER_LETTER = -3.0
_FITS_A_LITTLE_WORSE = -5.0
_ALL_THE_TIME = asyncio.Semaphore(sys.maxsize)


@dataclass(frozen=True)
class Said:
    speaker: str
    at: float
    words: str
    heard_by: Mapping[str, float] | float
    misheard_as: str | None = None
    sounds_like: str | None = None
    unlike_themselves: float = 0.0
    unlike_everyone: bool = False
    lasts: float | None = None
    parts_words: bool = False

    @property
    def end(self) -> float:
        return self.at + (len(self.words.split()) * _WORD_SECONDS if self.lasts is None else self.lasts)

    def loudness(self, recording: str) -> float:
        return self.heard_by.get(recording, 0) if isinstance(self.heard_by, Mapping) else self.heard_by


def nth_recording(phone: str, number: int) -> str:
    return phone if number == 1 else f"{phone} {number}"


def sound_at(
    script: Sequence[Said], recording: str, background: float = 0.0
) -> Callable[[npt.NDArray[np.float64]], npt.NDArray[np.int16]]:

    def hears(at: npt.NDArray[np.float64]) -> npt.NDArray[np.int16]:
        times = torch.from_numpy(at)
        sound = background * _voice(f"the hiss of Phone {recording}", times)
        for said in script:
            if loudness := said.loudness(recording):
                talking = (times >= said.at) & (times < said.end)
                ends_a_word = (times - said.at) % _WORD_SECONDS >= _WORD_SECONDS - _BETWEEN_WORDS_SECONDS
                softer = said.parts_words & ends_a_word
                sound += (
                    talking
                    * loudness
                    * torch.where(softer, _SOFTER, 1.0)
                    * _voice(f"{said.speaker} {said.words}", times - said.at)
                )
        return (sound * 32767).round().short().numpy()

    return hears


@functools.lru_cache(maxsize=512)
def _hiss(speaker: str, second: int) -> torch.Tensor:
    generator = torch.Generator().manual_seed(zlib.crc32(f"{speaker} {second}".encode()))
    return torch.randn(_SOUND_RATE, generator=generator, dtype=torch.float64)


def _voice(speaker: str, times: torch.Tensor) -> torch.Tensor:
    places = times * _SOUND_RATE
    first = places.floor().long()
    from_second = int(first.min()) // _SOUND_RATE
    seconds = range(from_second, int(first.max()) // _SOUND_RATE + 2)
    sound = torch.cat([_hiss(speaker, second) for second in seconds])
    first -= from_second * _SOUND_RATE
    between = places - places.floor()
    sounds: torch.Tensor = sound[first] * (1 - between) + sound[first + 1] * between
    return sounds


def _way(of: str, share: float) -> torch.Tensor:
    way = torch.randn(_WAY_NUMBERS, generator=torch.Generator().manual_seed(zlib.crc32(of.encode())))
    shared: torch.Tensor = math.sqrt(share) * way / way.norm()
    return shared


class _ModelsFailed(Exception):
    pass


class FakeListener:
    def __init__(self, script: Sequence[Said], *, fails_from: float = math.inf, hears_live_once: bool = False) -> None:
        torch.set_num_threads(1)
        self.streaming = Streaming(
            frame_samples=160, frames_per_step=48, first_chunk=10_280, chunk=10_640, reach_back=256
        )
        self._script = script
        self._fails_from = fails_from
        self._hears_live_once = hears_live_once
        self._heard_live = set[tuple[RecordingId, float, float]]()
        self._phones: dict[str, str] = {}
        self.answers = True
        self.has_time_to_hear = self.has_time_for_live = self.has_time_to_settle = _ALL_THE_TIME
        self._remembered = WeakSet[RememberedWhileHeld]()
        self._can_be_judged = WeakSet[_HeardInTheScript]()

    @property
    def recordings_remembered(self) -> int:
        return len(self._remembered)

    @property
    def phrases_remembered(self) -> int:
        return len(self._can_be_judged)

    def knows(self, phone: str, *, audio_key: AudioKey) -> None:
        self._phones[audio_key] = phone

    async def who_talks(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]:
        if any(step.starts_at >= self._fails_from for step in steps):
            raise _ModelsFailed("the scripted models fail")
        for step in steps:
            assert step.first_frame == 0 or step.so_far in self._remembered, "a Recording still on was forgotten"
            self._remembered.add(step.so_far)
        if not self.answers:
            await asyncio.Event().wait()
        await self.has_time_to_hear.acquire()
        return [self._chances(step) for step in steps]

    async def live(self, talking: Mapping[PhraseId, Stretch]) -> Mapping[PhraseId, HeardLive]:
        await self.has_time_for_live.acquire()
        stretches = {
            phrase: (each.recording, each.whole.starts_at, each.whole.seconds) for phrase, each in talking.items()
        }
        heard = {
            phrase: HeardLive(words, self._voiceprint(stretch))
            for phrase, stretch in talking.items()
            if not (self._hears_live_once and stretches[phrase] in self._heard_live) and (words := self._words(stretch))
        }
        self._heard_live.update(stretches.values())
        return heard

    async def settled(self, clearest_first: Sequence[Stretch]) -> "_HeardInTheScript | None":
        await self.has_time_to_settle.acquire()
        said = self._words(clearest_first[0])
        if not said:
            return None
        line = next((line for line in self._script if line.words == said), None)
        heard = said if line is None or line.misheard_as is None else line.misheard_as
        hearings = [HeardAs(_language_of(heard), _in_doubt(heard, said=said), _fit(heard, said=said))]
        if line is not None and line.sounds_like is not None:
            hearings = [
                replace(hearings[0], fit=_FITS_A_LITTLE_WORSE),
                HeardAs(_language_of(line.sounds_like), sure(line.sounds_like), 0.0),
            ]
        can_be_judged = _HeardInTheScript(said, tuple(hearings), self._voiceprint(clearest_first[0]))
        self._can_be_judged.add(can_be_judged)
        return can_be_judged

    def _heard_as(self, recording: RecordingId) -> str:
        phone = self._phones.get(recording.audio_key, recording.audio_key)
        return nth_recording(phone, recording.number)

    def _lines(self, recording: RecordingId) -> list[Said]:
        phone = self._heard_as(recording)
        return [said for said in self._script if said.loudness(phone)]

    def _chances(self, step: DiarizerStep) -> torch.Tensor:
        frame_seconds = self.streaming.seconds(1)
        frames = step.starts_at + torch.arange(self.streaming.frames_per_step, dtype=torch.float64) * frame_seconds
        chances = torch.zeros(len(frames), _REAL_SPEAKERS)
        lines = self._lines(step.recording)
        speakers = list(dict.fromkeys(said.speaker for said in lines))
        for said in lines:
            talking, speaker = (frames >= said.at) & (frames < said.end), speakers.index(said.speaker)
            chances[talking, speaker % _REAL_SPEAKERS] = 1.0
        return chances

    def _voiceprint(self, stretch: Stretch) -> tuple[float, ...]:
        talked: dict[tuple[str, float, bool], float] = {}
        phone = self._heard_as(stretch.recording)
        for said in self._lines(stretch.recording):
            for piece in stretch.tells_the_voice:
                within = piece.within(said.at, to=said.end).seconds
                sounds = said.speaker, said.unlike_themselves, said.unlike_everyone
                talked[sounds] = talked.get(sounds, 0.0) + within * said.loudness(phone)
        speaker, unlike, unlike_everyone = max(talked, key=talked.__getitem__)
        usual, other = _way(speaker, _PERSON_SHARE), _way(f"{speaker} unlike themselves", _PERSON_SHARE)
        person = math.sqrt(1 - unlike) * usual + math.sqrt(unlike) * other
        own = f"{phone} {speaker} {stretch.whole.starts_at} {stretch.whole.seconds}"
        everyone = -math.sqrt(_EVERYONE_SHARE) if unlike_everyone else math.sqrt(_EVERYONE_SHARE)
        return (everyone, *torch.cat([person, _way(own, _STRETCH_SHARE)]).tolist())

    def _words(self, stretch: Stretch) -> str:
        words = [
            (said.at + number * _WORD_SECONDS, word, _WORD_SECONDS if said.lasts is None else said.lasts)
            for said in self._lines(stretch.recording)
            for number, word in enumerate(said.words.split())
        ]
        return " ".join(word for start, word, lasts in sorted(words) if self._sounds(stretch, start, lasts=lasts))

    @staticmethod
    def _sounds(stretch: Stretch, start: float, *, lasts: float) -> bool:
        since, seconds = start + lasts * _INTO_A_WORD, lasts * _TELLS_A_WORD
        middle = stretch.whole.within(since, to=since + seconds)
        return middle.seconds >= seconds - _HALF_A_SAMPLE and bool(middle.samples.square().mean().sqrt() >= _SOUND)


@dataclass(frozen=True, eq=False)
class _HeardInTheScript:
    said: str
    hearings: Sequence[HeardAs]
    voiceprint: tuple[float, ...]

    async def judged(self, readings: Sequence[str], *, language: SpokenLanguage) -> Sequence[HeardAs]:
        said = self.said if _is_in(language, words=self.said) else ""
        return [HeardAs(language, _in_doubt(words, said=said), _fit(words, said=said)) for words in readings]


def _language_of(words: str) -> SpokenLanguage:
    return next(code for code in SPEAKABLE if _is_in(code, words=words))


def _is_in(language: SpokenLanguage, *, words: str) -> bool:
    return any(letter.isalpha() and may_be_heard(letter, languages=(language,)) for letter in words)


def _fit(words: str, *, said: str) -> float:
    one, other = as_heard(words).replace(" ", ""), as_heard(said).replace(" ", "")
    return 0.0 if one == other else _MISFIT_PER_LETTER * max(len(one), len(other))


def _in_doubt(words: str, *, said: str) -> Words:
    return spelled_as(words, [Part(word, word not in as_heard(said).split()) for word in as_heard(words).split()])
