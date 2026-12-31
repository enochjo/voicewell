import functools
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

import numpy as np
import numpy.typing as npt
import torch
from transformers import AutoConfig, AutoProcessor, BatchFeature, PreTrainedTokenizerBase

from voicewell.session.listener import RATE, HeardAs, as_heard
from voicewell.session.listener.model_files import model_folder
from voicewell.shared.languages import SPEAKABLE, LanguageCode, may_be_heard
from voicewell.shared.speech_models import CTC, CTC_LOSES_CLEAN_SOUND, LLM, SpeechModel, SpeechModels

__all__ = ["Encoder", "Letters", "Llm", "LoadedSpeechModels", "Memory", "Read", "WordsHeard", "load_speech_models"]

_MOST_CORRECTIONS = 12
_HISS = 0.01
_THE_END = "</s>"
_NO_FIT = 10_000.0
_HOPELESSLY_WORSE = 100.0
_LEVEL_GUARD = 1e-5

type _WrittenIn = tuple[LanguageCode, str]
type Encoder = Callable[[Sequence[torch.Tensor]], Sequence[torch.Tensor]]
type Llm = Callable[[torch.Tensor], Memory]


class Memory(Protocol):
    def reads(self, tokens: Sequence[int]) -> "Read": ...

    def without(self, *, last: int) -> "Memory": ...


@dataclass(frozen=True)
class Read:
    comes_next: torch.Tensor
    memory: Memory


@dataclass(frozen=True)
class WordsHeard:
    hearings: Sequence[HeardAs]
    judged: Callable[[Sequence[_WrittenIn]], Sequence[HeardAs]]


def load_speech_models(
    models: SpeechModels, *, encoder: Callable[[str], Encoder], llm: Callable[[str], Llm]
) -> "LoadedSpeechModels":
    ctc_folder, llm_folder = _folder(CTC[models.ctc]), _folder(LLM[models.llm])
    letters = _letters_in(
        llm_folder, blank=AutoConfig.from_pretrained(ctc_folder, local_files_only=True).blank_token_id
    )
    return LoadedSpeechModels(
        encoder(ctc_folder), llm(llm_folder), letters, loses_clean_sound=models.ctc in CTC_LOSES_CLEAN_SOUND
    )


class Letters:
    def __init__(
        self,
        tokens: Sequence[str],
        *,
        silent: Sequence[int],
        blank: int,
        ends: int,
        asks: Mapping[LanguageCode, Sequence[int]],
    ) -> None:
        self.blank, self.ends, self.asks = blank, ends, asks
        self.never_heard = _never_heard(tokens, languages=SPEAKABLE)
        self.never_in = {language: _never_heard(tokens, languages=(language,)) for language in SPEAKABLE}
        self._tokens = tokens
        self._silent = {*silent, blank}
        self._places = {letter: place for place, letter in enumerate(tokens) if len(letter) == 1}

    def spelled(self, words: str) -> list[int]:
        return [self._places[letter] for letter in words if letter in self._places] or [self._places[" "]]

    def written(self, letters: Sequence[int]) -> str:
        return "".join(self._tokens[letter] for letter in letters if letter not in self._silent).strip()


class LoadedSpeechModels:
    def __init__(self, encoder: Encoder, llm: Llm, letters: Letters, *, loses_clean_sound: bool) -> None:
        self._ctc = _Ctc(encoder, letters, loses_clean_sound=loses_clean_sound)
        self._llm = _Corrector(llm, letters)

    def live(self, sounds: Sequence[torch.Tensor]) -> list[str]:
        return [self._ctc.written(chances) for chances in self._ctc.chances(sounds)]

    def settled(self, clearest_first: Sequence[torch.Tensor]) -> WordsHeard:
        chances, *through_others = (self._ctc.chances([sound])[0] for sound in clearest_first)
        drafts, heard = self._ctc.in_each_language(chances), self._llm.hears(clearest_first[0])
        likely = self._ctc.likely(chances, drafts)
        corrected = (
            {}
            if self._ctc.nothing_was_said(drafts)
            else {language: self._llm.corrected(heard, drafts[language], language) for language in likely}
        )
        said = {
            (language, words): None
            for written in (drafts, corrected, *map(self._ctc.in_each_language, through_others))
            for language, words in written.items()
            if language in likely and as_heard(words)
        }
        judged = functools.partial(self._judged, chances=chances, heard=heard)
        return WordsHeard(judged([*said]) if said else (), judged)

    @torch.inference_mode()
    def _judged(self, said: Sequence[_WrittenIn], *, chances: torch.Tensor, heard: Memory) -> Sequence[HeardAs]:
        plain = [(language, as_heard(words)) for language, words in said]
        by_ctc = self._ctc.fits(chances, [words for _, words in plain])
        by_llm = [self._llm.fit(heard, words, language) for language, words in plain]
        return [
            HeardAs(language, words, (one + other) / 2)
            for (language, words), one, other in zip(said, by_ctc, by_llm, strict=True)
        ]


class _Ctc:
    def __init__(self, encoder: Encoder, letters: Letters, *, loses_clean_sound: bool) -> None:
        self._encoder = encoder
        self._letters = letters
        self._loses_clean_sound = loses_clean_sound

    def chances(self, sounds: Sequence[torch.Tensor]) -> Sequence[torch.Tensor]:
        if not self._loses_clean_sound:
            return self._encoder([*map(_even, sounds)])
        heard = self._encoder([*map(_even, sounds), *(_even(_with_hiss(sound)) for sound in sounds)])
        return [
            max(either, key=lambda chances: len("".join(self.written(chances).split())))
            for either in zip(heard[: len(sounds)], heard[len(sounds) :], strict=True)
        ]

    def written(self, chances: torch.Tensor) -> str:
        return self._likeliest(chances, never=self._letters.never_heard)

    def in_each_language(self, chances: torch.Tensor) -> dict[LanguageCode, str]:
        return {language: self._likeliest(chances, never=never) for language, never in self._letters.never_in.items()}

    def nothing_was_said(self, drafts: Mapping[LanguageCode, str]) -> bool:
        return self._loses_clean_sound and not any(map(as_heard, drafts.values()))

    def likely(self, chances: torch.Tensor, drafts: Mapping[LanguageCode, str]) -> Sequence[LanguageCode]:
        heard = {language: words for language, draft in drafts.items() if (words := as_heard(draft))}
        if not heard:
            return SPEAKABLE
        fits = dict(zip(heard, self.fits(chances, [*heard.values()]), strict=True))
        return [language for language, fit in fits.items() if fit > max(fits.values()) - _HOPELESSLY_WORSE]

    def fits(self, chances: torch.Tensor, said: Sequence[str]) -> list[float]:
        spelled = [torch.tensor(self._letters.spelled(words)) for words in said]
        losses = torch.nn.functional.ctc_loss(
            _without(self._letters.never_heard, chances).log_softmax(dim=-1)[:, None].expand(-1, len(said), -1),
            torch.nn.utils.rnn.pad_sequence(spelled, batch_first=True).to(chances.device),
            torch.full((len(said),), len(chances)),
            torch.tensor([len(each) for each in spelled]),
            blank=self._letters.blank,
            reduction="none",
        )
        fits: list[float] = (-losses.clamp(max=_NO_FIT)).tolist()
        return fits

    def _likeliest(self, chances: torch.Tensor, *, never: Sequence[int]) -> str:
        return self._letters.written(torch.unique_consecutive(_without(never, chances).argmax(dim=-1)).tolist())


class _Corrector:
    def __init__(self, llm: Llm, letters: Letters) -> None:
        self._llm = llm
        self._letters = letters

    def hears(self, sound: torch.Tensor) -> Memory:
        return self._llm(_even(sound))

    def corrected(self, heard: Memory, draft: str, language: LanguageCode) -> str:
        first, never = self._letters.spelled(draft), self._letters.never_in[language]
        agreed = list[int]()
        unread: Sequence[int] = self._letters.asks[language]
        expected: Sequence[int] = first
        for _ in range(_MOST_CORRECTIONS):
            read = heard.reads([*unread, *expected])
            likeliest: list[int] = _without(never, read.comes_next[len(unread) - 1 :]).argmax(dim=-1).tolist()
            told = [*expected, self._letters.ends]
            differs = next((n for n, letter in enumerate(told) if likeliest[n] != letter), None)
            if differs is None:
                break
            agreed += expected[:differs]
            if likeliest[differs] == self._letters.ends:
                return self._letters.written(agreed)
            heard = read.memory.without(last=len(expected) - differs)
            unread = [likeliest[differs]]
            agreed += unread
            expected = _what_follows(agreed, draft=first)
        return self._letters.written([*agreed, *expected])

    def fit(self, heard: Memory, words: str, language: LanguageCode) -> float:
        asks, spelled = self._letters.asks[language], self._letters.spelled(words)
        chances = heard.reads([*asks, *spelled]).comes_next[len(asks) - 1 :].log_softmax(dim=-1)
        letters = torch.tensor([*spelled, self._letters.ends], device=chances.device)
        return max(float(chances.gather(-1, letters[:, None]).sum()), -_NO_FIT)


class _WordsProcessor(Protocol):
    tokenizer: PreTrainedTokenizerBase
    audio_token_id: int

    def apply_transcription_request(
        self, sound: npt.NDArray[np.float32], *, language: LanguageCode
    ) -> BatchFeature: ...


def _folder(model: SpeechModel) -> str:
    return model_folder(model.name, revision=model.revision)


def _letters_in(folder: str, *, blank: int) -> Letters:
    read: Callable[[str], _WordsProcessor] = AutoProcessor.from_pretrained
    processor = read(folder)
    tokenizer = processor.tokenizer
    tokens = tokenizer.convert_ids_to_tokens(list(range(tokenizer.vocab_size)))
    assert isinstance(tokens, list), "each of many tokens has its letters"
    ends = tokenizer.convert_tokens_to_ids(_THE_END)
    assert isinstance(ends, int), "one token ends what is written"
    silence = np.zeros(RATE, dtype=np.float32)
    prompts = {
        language: processor.apply_transcription_request(silence, language=language)["input_ids"][0].tolist()
        for language in SPEAKABLE
    }
    asks = {
        language: [token for token in prompt if token != processor.audio_token_id]
        for language, prompt in prompts.items()
    }
    return Letters(tokens, silent=tokenizer.all_special_ids, blank=blank, ends=ends, asks=asks)


def _never_heard(tokens: Sequence[str], *, languages: Sequence[LanguageCode]) -> list[int]:
    return [
        place
        for place, letter in enumerate(tokens)
        if len(letter) == 1 and not may_be_heard(letter, languages=languages)
    ]


def _even(sound: torch.Tensor) -> torch.Tensor:
    return (sound - sound.mean()) / (sound.var(correction=0) + _LEVEL_GUARD).sqrt()


def _with_hiss(sound: torch.Tensor) -> torch.Tensor:
    return sound + _HISS * torch.randn(len(sound), generator=torch.Generator().manual_seed(0))


def _without(never: Sequence[int], chances: torch.Tensor) -> torch.Tensor:
    allowed = chances.clone()
    allowed[:, never] = -torch.inf
    return allowed


def _what_follows(so_far: Sequence[int], *, draft: Sequence[int]) -> Sequence[int]:
    changes = list(range(len(draft) + 1))
    for letter in so_far:
        before, changes = changes, [changes[0] + 1]
        for place, drafted in enumerate(draft, start=1):
            changes.append(min(before[place] + 1, changes[-1] + 1, before[place - 1] + (letter != drafted)))
    fewest = min(changes)
    return draft[max(place for place, needed in enumerate(changes) if needed == fewest) :]
