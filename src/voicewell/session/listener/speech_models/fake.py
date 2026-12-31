import itertools
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace

import torch

from voicewell.session.listener import RATE
from voicewell.session.listener.speech_models import Letters, Read
from voicewell.shared.languages import SPEAKABLE, LanguageCode

_SILENCE, _ENDS = 0, 1
_ASKS: Mapping[LanguageCode, int] = {language: _ENDS + place for place, language in enumerate(SPEAKABLE, start=1)}
_SURE = 20.0
_RATHER_SILENCE = 1.0
_SOUND_A_FRAME = RATE // 50


@dataclass(frozen=True)
class Drafted:
    words: str
    less_sure_of: Mapping[str, float] = field(default_factory=dict)


class FakeSpeechModels:
    def __init__(self, *drafted: Drafted, llm_hears: Mapping[LanguageCode, str]) -> None:
        said = "".join([*(each.words + "".join(each.less_sure_of) for each in drafted), *llm_hears.values(), " "])
        self._tokens = ["<s>", "</s>", *(f"<{language}>" for language in SPEAKABLE), *sorted(set(said))]
        self._drafted = drafted
        self._llm_hears = llm_hears
        self.letters = Letters(
            self._tokens,
            silent=[_SILENCE, _ENDS, *_ASKS.values()],
            blank=_SILENCE,
            ends=_ENDS,
            asks={language: [token] for language, token in _ASKS.items()},
        )
        self.seconds_heard = list[float]()
        self.letters_read = 0
        self.sounds = [torch.zeros(number) for number, _ in enumerate(drafted, start=1)]

    def encoder(self, sounds: Sequence[torch.Tensor]) -> Sequence[torch.Tensor]:
        return [self._chances(self._drafted[len(sound) - 1]) for sound in sounds]

    def spoken(self, words: str) -> torch.Tensor:
        tones = [self._tone(self._tokens.index(letter)) for letter in words]
        return torch.cat([torch.cat([tone, torch.zeros(3 * _SOUND_A_FRAME)]) for tone in tones])

    def hears_tones(self, sounds: Sequence[torch.Tensor]) -> Sequence[torch.Tensor]:
        self.seconds_heard += [len(sound) / RATE for sound in sounds]
        return [
            self._by_tone(sound[: len(sound) // _SOUND_A_FRAME * _SOUND_A_FRAME].reshape(-1, _SOUND_A_FRAME))
            for sound in sounds
        ]

    def llm(self, _sound: torch.Tensor) -> "_MadeUpMemory":
        return _MadeUpMemory(self, ())

    def comes_after(self, read: Sequence[int]) -> torch.Tensor:
        asked, *letters = read
        language = next(language for language, token in _ASKS.items() if token == asked)
        said = [*map(self._tokens.index, self._llm_hears.get(language, "")), _ENDS]
        return self._surest({said[min(len(letters), len(said) - 1)]: _SURE})

    def _chances(self, drafted: Drafted) -> torch.Tensor:
        frames = [self._surest({_SILENCE: _SURE})]
        less_sure = {**drafted.less_sure_of, drafted.words: 0.0}
        for letters in itertools.zip_longest(*less_sure):
            sure = {
                self._tokens.index(letter): _SURE - by
                for letter, by in zip(letters, less_sure.values(), strict=True)
                if letter is not None
            }
            frames += [self._surest({_SILENCE: _RATHER_SILENCE, **sure}), self._surest({_SILENCE: _SURE})]
        return torch.stack(frames)

    def _tone(self, token: int) -> torch.Tensor:
        return torch.sin(2 * torch.pi * token * torch.arange(5 * _SOUND_A_FRAME) / _SOUND_A_FRAME)

    def _by_tone(self, frames: torch.Tensor) -> torch.Tensor:
        loud: torch.Tensor = torch.fft.rfft(frames).abs()
        return loud[:, : len(self._tokens)]

    def _surest(self, sure: Mapping[int, float]) -> torch.Tensor:
        return torch.tensor([sure.get(token, 0.0) for token in range(len(self._tokens))])


@dataclass(frozen=True)
class _MadeUpMemory:
    models: FakeSpeechModels
    read: tuple[int, ...]

    def reads(self, tokens: Sequence[int]) -> Read:
        self.models.letters_read += len(tokens)
        read = (*self.read, *tokens)
        nexts = [self.models.comes_after(read[: until + 1]) for until in range(len(self.read), len(read))]
        return Read(torch.stack(nexts), replace(self, read=read))

    def without(self, *, last: int) -> "_MadeUpMemory":
        return replace(self, read=self.read[: len(self.read) - last])
