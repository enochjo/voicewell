import functools
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import groupby, pairwise
from typing import Protocol

import numpy as np
import numpy.typing as npt
import torch
import torchaudio.functional
from transformers import AutoConfig, AutoProcessor, BatchFeature, PreTrainedTokenizerBase

from voicewell.session.ids import PhraseId
from voicewell.session.listener import HOPELESSLY_WORSE, MAY_END_A_WORD, RATE, HeardAs, as_heard, spelled_as
from voicewell.session.listener.model_files import model_folder
from voicewell.session.messages import Part
from voicewell.shared.languages import SPEAKABLE, SpokenLanguage, may_be_heard
from voicewell.shared.machines import GpuMaker
from voicewell.shared.speech_models import CTC, LLM, Download, SpeechModels

__all__ = [
    "Does",
    "Encoder",
    "Letters",
    "Llm",
    "LoadedSpeechModels",
    "Memory",
    "WordsHeard",
    "load_speech_models",
]

_LLMS_SHARE_OF_THE_FIT = 0.5
_IN_DOUBT_PER_LETTER = -0.7
_MOST_CORRECTIONS = 12
_READS_AHEAD_AT_LEAST = 4
_SAMPLES_A_FRAME = RATE // 50
_THE_END = "</s>"
_NO_FIT = 10_000.0
_LEVEL_GUARD = 1e-5

type _WrittenIn = tuple[SpokenLanguage, str]
type Encoder = Callable[[Sequence[torch.Tensor]], Sequence[torch.Tensor]]
type Llm = Callable[[torch.Tensor], Memory]


class Memory(Protocol):
    def reads(self, tokens: Sequence[int], *, after: int) -> torch.Tensor: ...


@dataclass(frozen=True)
class WordsHeard:
    hearings: Sequence[HeardAs]
    judged: Callable[[Sequence[_WrittenIn]], Awaitable[Sequence[HeardAs]]]


class Does(Protocol):
    async def __call__[A, B](self, work: Callable[[A], B], on: A) -> B: ...


def load_speech_models(
    models: SpeechModels, does: Does, *, maker: GpuMaker, encoder: Callable[[str], Encoder], llm: Callable[[str], Llm]
) -> "LoadedSpeechModels":
    ctc_folder, llm_folder = _folder(CTC[models.ctc].download_for(maker)), _folder(LLM[models.llm].download_for(maker))
    letters = _letters_in(
        llm_folder, blank=AutoConfig.from_pretrained(ctc_folder, local_files_only=True).blank_token_id
    )
    return LoadedSpeechModels(encoder(ctc_folder), llm(llm_folder), letters, does=does)


class Letters:
    def __init__(
        self,
        tokens: Sequence[str],
        *,
        silent: Sequence[int],
        blank: int,
        ends: int,
        asks: Mapping[SpokenLanguage, Sequence[int]],
    ) -> None:
        self.blank, self.ends, self.asks = blank, ends, asks
        self.never_heard = _never_heard(tokens, languages=SPEAKABLE)
        self.never_in = {language: _never_heard(tokens, languages=(language,)) for language in SPEAKABLE}
        self._tokens = tokens
        self._silent = {*silent, blank}
        self._places = {letter: place for place, letter in enumerate(tokens) if len(letter) == 1}

    def spelled(self, words: str) -> list[int]:
        return [self._places[letter] for letter in words if letter in self._places] or [self._places[" "]]

    def in_doubt(self, words: str, letter_fits: Sequence[float]) -> Sequence[Part]:
        known = iter(letter_fits)
        fits = [next(known) if letter in self._places else -_NO_FIT for letter in words]
        return [
            Part(word[0], sum(fits[word.start() : word.end()]) < _IN_DOUBT_PER_LETTER * len(word[0]))
            for word in MAY_END_A_WORD.finditer(words)
        ]

    def written(self, letters: Sequence[int]) -> str:
        return "".join(self._tokens[letter] for letter in letters if letter not in self._silent).strip()


class LoadedSpeechModels:
    def __init__(self, encoder: Encoder, llm: Llm, letters: Letters, *, does: Does) -> None:
        self._does = does
        self._letters = letters
        self._ctc = _Ctc(encoder, letters)
        self._llm = _Corrector(llm, letters)

    def live(self, phrases: Mapping[PhraseId, torch.Tensor]) -> Mapping[PhraseId, str]:
        return dict(zip(phrases, self._ctc.written_live([*phrases.values()]), strict=True))

    async def settled(self, clearest_first: Sequence[torch.Tensor]) -> WordsHeard | None:
        clearest, *others = [await self._does(self._ctc.drafted, sound) for sound in clearest_first]
        chances, drafts, of_others = clearest.chances, clearest.drafts, [each.drafts for each in others]
        if not any(as_heard(words) for written in (drafts, *of_others) for words in written.values()):
            return None
        heard = await self._does(self._llm.hears, clearest_first[0])
        likely = await self._does(functools.partial(self._ctc.likely, chances), drafts)
        corrected = {language: await self._corrected(heard, drafts[language], language) for language in likely}
        said = {
            (language, words): None
            for written in (drafts, corrected, *of_others)
            for language, words in written.items()
            if language in (likely or SPEAKABLE) and as_heard(words)
        }
        judged = functools.partial(self._judged, chances=chances, heard=heard)
        return WordsHeard(await judged([*said]), judged)

    async def _corrected(self, heard: "_HeardByLlm", draft: str, language: SpokenLanguage) -> str:
        reading = self._llm.begins(heard, draft, language)
        while isinstance(reading, _Reading):
            reading = await self._does(self._llm.reads_on, reading)
        return reading

    async def _judged(
        self, said: Sequence[_WrittenIn], *, chances: torch.Tensor, heard: "_HeardByLlm"
    ) -> Sequence[HeardAs]:
        plain = [(language, as_heard(words)) for language, words in said]
        fits = await self._does(functools.partial(self._ctc.fits, chances), [words for _, words in plain])
        letter_fits = await self._does(functools.partial(self._ctc.letter_fits, chances), [words for _, words in plain])
        judged = []
        for (language, words), each, fit, by_ctc in zip(said, plain, fits, letter_fits, strict=True):
            by_llm = await self._does(functools.partial(self._llm.letter_fits, heard), each)
            by_both = [_both(one, by_llm=other) for one, other in zip(by_ctc, by_llm, strict=False)]
            says = spelled_as(words, self._letters.in_doubt(each[1], by_both))
            judged.append(HeardAs(language, says, _both(fit, by_llm=max(sum(by_llm), -_NO_FIT))))
        return judged


def _both(by_ctc: float, *, by_llm: float) -> float:
    return by_ctc + _LLMS_SHARE_OF_THE_FIT * (by_llm - by_ctc)


@dataclass(frozen=True)
class _InEachLanguage:
    chances: torch.Tensor
    drafts: Mapping[SpokenLanguage, str]


class _Ctc:
    def __init__(self, encoder: Encoder, letters: Letters) -> None:
        self._encoder = encoder
        self._letters = letters

    def chances(self, sounds: Sequence[torch.Tensor]) -> Sequence[torch.Tensor]:
        return self._encoder([*map(_even, sounds)])

    def drafted(self, sound: torch.Tensor) -> _InEachLanguage:
        (chances,) = self.chances([sound])
        never_in = self._letters.never_in.items()
        return _InEachLanguage(
            chances, {language: self._likeliest(chances, never=never) for language, never in never_in}
        )

    def written_live(self, sounds: Sequence[torch.Tensor]) -> Sequence[str]:
        return [
            self._likeliest(chances[: len(sound) // _SAMPLES_A_FRAME], never=self._letters.never_heard)
            for sound, chances in zip(sounds, self.chances(sounds), strict=True)
        ]

    def likely(self, chances: torch.Tensor, drafts: Mapping[SpokenLanguage, str]) -> Sequence[SpokenLanguage]:
        heard = {language: words for language, draft in drafts.items() if (words := as_heard(draft))}
        if not heard:
            return ()
        fits = dict(zip(heard, self.fits(chances, [*heard.values()]), strict=True))
        return [language for language, fit in fits.items() if fit > max(fits.values()) - HOPELESSLY_WORSE]

    def fits(self, chances: torch.Tensor, said: Sequence[str]) -> list[float]:
        spelled = [torch.tensor(self._letters.spelled(words)) for words in said]
        losses = torch.nn.functional.ctc_loss(
            _without(self._letters.never_heard, chances=chances).log_softmax(dim=-1)[:, None].expand(-1, len(said), -1),
            torch.nn.utils.rnn.pad_sequence(spelled, batch_first=True).to(chances.device),
            torch.full((len(said),), len(chances)),
            torch.tensor([len(each) for each in spelled]),
            blank=self._letters.blank,
            reduction="none",
        )
        fits: list[float] = (-losses.clamp(max=_NO_FIT)).tolist()
        return fits

    def letter_fits(self, chances: torch.Tensor, said: Sequence[str]) -> Sequence[Sequence[float]]:
        allowed = _without(self._letters.never_heard, chances=chances).log_softmax(dim=-1).clamp(min=-_NO_FIT).cpu()
        return [self._lined_up(allowed, self._letters.spelled(words)) for words in said]

    def _lined_up(self, chances: torch.Tensor, spelled: Sequence[int]) -> Sequence[float]:
        if len(spelled) + sum(one == other for one, other in pairwise(spelled)) > len(chances):
            return [-_NO_FIT] * len(spelled)
        lined_up = torchaudio.functional.forced_align(
            chances[None], torch.tensor([[*spelled]]), blank=self._letters.blank
        )
        frames = zip(*(each[0].tolist() for each in lined_up), strict=True)
        return [
            max(fit for _, fit in frames_of_it)
            for letter, frames_of_it in groupby(frames, key=lambda frame: frame[0])
            if letter != self._letters.blank
        ]

    def _likeliest(self, chances: torch.Tensor, *, never: torch.Tensor) -> str:
        frames = _without(never, chances=chances).argmax(dim=-1)
        return self._letters.written(torch.unique_consecutive(frames).tolist())


class _HeardByLlm:
    def __init__(self, memory: Memory, letters: Letters) -> None:
        self._memory = memory
        self._letters = letters
        self._read: Sequence[int] = ()
        self._comes_next = torch.zeros(0)
        self._letter_fits = dict[tuple[SpokenLanguage, tuple[int, ...]], Sequence[float]]()

    def after(self, language: SpokenLanguage, written: Sequence[int]) -> torch.Tensor:
        asks = self._letters.asks[language]
        tokens = [*asks, *written]
        known = next(
            (place for place, pair in enumerate(zip(self._read, tokens, strict=False)) if pair[0] != pair[1]),
            min(len(self._read), len(tokens)),
        )
        if known < len(tokens):
            new = self._memory.reads(tokens[known:], after=known).log_softmax(dim=-1)
            self._read, self._comes_next = tokens, torch.cat([self._comes_next[:known].to(new), new])
        return self._comes_next[len(asks) - 1 : len(tokens)]

    def letter_fits(self, language: SpokenLanguage, written: Sequence[int]) -> Sequence[float]:
        if (language, tuple(written)) not in self._letter_fits:
            self.keeps_fits(language, written)
        return self._letter_fits[language, tuple(written)]

    def keeps_fits(self, language: SpokenLanguage, written: Sequence[int]) -> None:
        chances = self.after(language, written)
        told = torch.tensor([*written, self._letters.ends], device=chances.device)
        self._letter_fits[language, tuple(written)] = chances.gather(-1, told[:, None])[:, 0].tolist()


@dataclass(frozen=True)
class _Reading:
    heard: _HeardByLlm
    language: SpokenLanguage
    draft: Sequence[int]
    agreed: Sequence[int]
    expected: Sequence[int]
    ahead: int
    corrections: int


class _Corrector:
    def __init__(self, llm: Llm, letters: Letters) -> None:
        self._llm = llm
        self._letters = letters

    def hears(self, sound: torch.Tensor) -> _HeardByLlm:
        return _HeardByLlm(self._llm(_even(sound)), self._letters)

    def begins(self, heard: _HeardByLlm, draft: str, language: SpokenLanguage) -> "_Reading | str":
        first = self._letters.spelled(draft)
        return _Reading(heard, language, draft=first, agreed=(), expected=first, ahead=len(first), corrections=0)

    def reads_on(self, so_far: _Reading) -> "_Reading | str":
        expected, ends = so_far.expected[: so_far.ahead], self._letters.ends
        told = [*so_far.expected, ends][: so_far.ahead + 1]
        written = [*so_far.agreed, *expected]
        chances = so_far.heard.after(so_far.language, written)[len(so_far.agreed) :]
        if told[-1] == ends:
            so_far.heard.keeps_fits(so_far.language, written)
        likeliest: list[int] = (
            _without(self._letters.never_in[so_far.language], chances=chances).argmax(dim=-1).tolist()
        )
        differs = next((n for n, letter in enumerate(told) if likeliest[n] != letter), len(expected))
        agreed, letter = [*so_far.agreed, *expected[:differs]], likeliest[differs]
        if letter == ends:
            return self._letters.written(agreed)
        agreed.append(letter)
        if letter == told[differs]:
            return replace(so_far, agreed=agreed, expected=so_far.expected[len(told) :], ahead=2 * so_far.ahead)
        follows = _what_follows(agreed, draft=so_far.draft)
        if so_far.corrections + 1 == _MOST_CORRECTIONS:
            return self._letters.written([*agreed, *follows])
        ahead = max(_READS_AHEAD_AT_LEAST, 2 * differs)
        return replace(so_far, agreed=agreed, expected=follows, ahead=ahead, corrections=so_far.corrections + 1)

    def letter_fits(self, heard: _HeardByLlm, said: _WrittenIn) -> Sequence[float]:
        language, words = said
        return heard.letter_fits(language, self._letters.spelled(words))


class _WordsProcessor(Protocol):
    tokenizer: PreTrainedTokenizerBase
    audio_token_id: int

    def apply_transcription_request(
        self, sound: npt.NDArray[np.float32], *, language: SpokenLanguage
    ) -> BatchFeature: ...


def _folder(model: Download) -> str:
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


def _never_heard(tokens: Sequence[str], *, languages: Sequence[SpokenLanguage]) -> torch.Tensor:
    return torch.tensor(
        [
            place
            for place, letter in enumerate(tokens)
            if len(letter) == 1 and not may_be_heard(letter, languages=languages)
        ],
        dtype=torch.long,
    )


def _even(sound: torch.Tensor) -> torch.Tensor:
    return (sound - sound.mean()) / (sound.var(correction=0) + _LEVEL_GUARD).sqrt()


def _without(never: torch.Tensor, *, chances: torch.Tensor) -> torch.Tensor:
    return chances.index_fill(-1, never.to(chances.device), -torch.inf)


def _what_follows(so_far: Sequence[int], *, draft: Sequence[int]) -> Sequence[int]:
    changes = list(range(len(draft) + 1))
    for letter in so_far:
        before, changes = changes, [changes[0] + 1]
        for place, drafted in enumerate(draft, start=1):
            changes.append(min(before[place] + 1, changes[-1] + 1, before[place - 1] + (letter != drafted)))
    fewest = min(changes)
    return draft[max(place for place, needed in enumerate(changes) if needed == fewest) :]
