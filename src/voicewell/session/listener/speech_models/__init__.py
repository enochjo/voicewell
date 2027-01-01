import functools
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Protocol

import numpy as np
import numpy.typing as npt
import torch
from transformers import AutoConfig, AutoProcessor, BatchFeature, PreTrainedTokenizerBase

from voicewell.session.listener import HOPELESSLY_WORSE, RATE, HeardAs, Word, as_heard
from voicewell.session.listener.model_files import model_folder
from voicewell.shared.languages import SPEAKABLE, SpokenLanguage, may_be_heard
from voicewell.shared.speech_models import CTC, LLM, SpeechModel, SpeechModels

__all__ = [
    "AmongOthers",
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
_MOST_CORRECTIONS = 24
_READS_AHEAD_AT_LEAST = 4
_SAMPLES_A_FRAME = RATE // 50
_FRAME_SECONDS = _SAMPLES_A_FRAME / RATE
_KHMER_JOINS = "\u17d2"
_THE_END = "</s>"
_NO_FIT = 10_000.0
_LEVEL_GUARD = 1e-5

type _WrittenIn = tuple[SpokenLanguage, str]
type Encoder = Callable[[Sequence[torch.Tensor]], Sequence[torch.Tensor]]
type Llm = Callable[[torch.Tensor], Memory]


class Memory(Protocol):
    def reads(self, tokens: Sequence[int], *, after: int) -> torch.Tensor: ...


@dataclass(frozen=True)
class AmongOthers:
    around: torch.Tensor
    itself: torch.Tensor
    since: float


@dataclass(frozen=True)
class WordsHeard:
    hearings: Sequence[HeardAs]
    judged: Callable[[Sequence[_WrittenIn]], Awaitable[Sequence[HeardAs]]]


class Does(Protocol):
    async def __call__[A, B](self, work: Callable[[A], B], on: A) -> B: ...


def load_speech_models(
    models: SpeechModels, does: Does, *, encoder: Callable[[str], Encoder], llm: Callable[[str], Llm]
) -> "LoadedSpeechModels":
    ctc_folder, llm_folder = _folder(CTC[models.ctc]), _folder(LLM[models.llm])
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

    def letter(self, letter: int) -> str:
        return "" if letter in self._silent else self._tokens[letter]

    def written(self, letters: Sequence[int]) -> str:
        return "".join(self._tokens[letter] for letter in letters if letter not in self._silent).strip()


class LoadedSpeechModels:
    def __init__(self, encoder: Encoder, llm: Llm, letters: Letters, *, does: Does) -> None:
        self._does = does
        self._ctc = _Ctc(encoder, letters)
        self._llm = _Corrector(llm, letters)

    def as_said(self, sounds: Sequence[torch.Tensor]) -> Sequence[Sequence[Word]]:
        return self._ctc.as_said(sounds)

    async def settled(self, clearest_first: Sequence[AmongOthers]) -> WordsHeard | None:
        for sound in clearest_first:
            drafted = await self._does(self._ctc.drafted, sound)
            if any(as_heard(words) for words in drafted.drafts.values()):
                return await self._made_out(sound, drafted.chances, drafted.drafts)
        return None

    async def _made_out(
        self, sound: AmongOthers, chances: torch.Tensor, drafts: Mapping[SpokenLanguage, str]
    ) -> WordsHeard:
        heard = await self._does(self._llm.hears, sound.itself)
        likely = await self._does(functools.partial(self._ctc.likely, chances), drafts)
        corrected = {language: await self._corrected(heard, drafts[language], language) for language in likely}
        said = {
            (language, words): None
            for written in (drafts, corrected)
            for language, words in written.items()
            if language in likely and as_heard(words)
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
        by_ctc = await self._does(functools.partial(self._ctc.fits, chances), [words for _, words in plain])
        by_llm = [await self._does(functools.partial(self._llm.fit, heard), each) for each in plain]
        return [
            HeardAs(language, words, one + _LLMS_SHARE_OF_THE_FIT * (other - one))
            for (language, words), one, other in zip(said, by_ctc, by_llm, strict=True)
        ]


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

    def drafted(self, sound: AmongOthers) -> _InEachLanguage:
        (around,) = self.chances([sound.around])
        since = round(sound.since / _FRAME_SECONDS)
        chances = around[since : since + len(sound.itself) // _SAMPLES_A_FRAME]
        never_in = self._letters.never_in.items()
        return _InEachLanguage(
            chances, {language: self._likeliest(chances, never=never) for language, never in never_in}
        )

    def as_said(self, sounds: Sequence[torch.Tensor]) -> Sequence[Sequence[Word]]:
        return [
            self._words(chances[: len(sound) // _SAMPLES_A_FRAME])
            for sound, chances in zip(sounds, self.chances(sounds), strict=True)
        ]

    def _words(self, chances: torch.Tensor) -> Sequence[Word]:
        frames = _without(self._letters.never_heard, chances).argmax(dim=-1)
        written, lasts = torch.unique_consecutive(frames, return_counts=True)
        words, starts_anew, frame = list[Word](), True, 0
        for letter, frames_long in zip(written.tolist(), lasts.tolist(), strict=True):
            start, end = frame * _FRAME_SECONDS, (frame + frames_long) * _FRAME_SECONDS
            frame += frames_long
            text = self._letters.letter(letter)
            if not text:
                continue
            if text == " ":
                starts_anew = True
            elif starts_anew or _may_part(words[-1].letters, then=text):
                spaced = f" {text}" if starts_anew else text
                words.append(Word(spaced, (start,) * len(spaced), end))
                starts_anew = False
            else:
                words[-1] = Word(words[-1].letters + text, (*words[-1].starts, *(start,) * len(text)), end)
        return words

    def likely(self, chances: torch.Tensor, drafts: Mapping[SpokenLanguage, str]) -> Sequence[SpokenLanguage]:
        heard = {language: words for language, draft in drafts.items() if (words := as_heard(draft))}
        if not heard:
            return ()
        fits = dict(zip(heard, self.fits(chances, [*heard.values()]), strict=True))
        return [language for language, fit in fits.items() if fit > max(fits.values()) - HOPELESSLY_WORSE]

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
        frames = _without(never, chances).argmax(dim=-1)
        return self._letters.written(torch.unique_consecutive(frames).tolist())


class _HeardByLlm:
    def __init__(self, memory: Memory) -> None:
        self._memory = memory
        self._read: Sequence[int] = ()
        self._comes_next = torch.zeros(0)
        self._fits = dict[tuple[int, ...], float]()

    def after(self, tokens: Sequence[int]) -> torch.Tensor:
        known = next(
            (place for place, pair in enumerate(zip(self._read, tokens, strict=False)) if pair[0] != pair[1]),
            min(len(self._read), len(tokens)),
        )
        if known < len(tokens):
            new = self._memory.reads(tokens[known:], after=known).log_softmax(dim=-1)
            self._read, self._comes_next = tokens, torch.cat([self._comes_next[:known].to(new), new])
        return self._comes_next[: len(tokens)]

    def fit(self, asked: Sequence[int], *, letters: Sequence[int], ends: int) -> float:
        told = (*asked, *letters, ends)
        if told not in self._fits:
            chances = self.after(told[:-1])[len(asked) - 1 :]
            written = torch.tensor(told[len(asked) :], device=chances.device)
            self._fits[told] = float(chances.gather(-1, written[:, None]).sum())
        return self._fits[told]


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
        return _HeardByLlm(self._llm(_even(sound)))

    def begins(self, heard: _HeardByLlm, draft: str, language: SpokenLanguage) -> "_Reading | str":
        first = self._letters.spelled(draft)
        return _Reading(heard, language, draft=first, agreed=(), expected=first, ahead=len(first), corrections=0)

    def reads_on(self, so_far: _Reading) -> "_Reading | str":
        expected, ends = so_far.expected[: so_far.ahead], self._letters.ends
        told = [*so_far.expected, ends][: so_far.ahead + 1]
        asked = [*self._letters.asks[so_far.language], *so_far.agreed]
        chances = so_far.heard.after([*asked, *expected])[len(asked) - 1 :]
        if told[-1] == ends:
            so_far.heard.fit(asked, letters=expected, ends=ends)
        likeliest: list[int] = _without(self._letters.never_in[so_far.language], chances).argmax(dim=-1).tolist()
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

    def fit(self, heard: _HeardByLlm, said: _WrittenIn) -> float:
        language, words = said
        fit = heard.fit(self._letters.asks[language], letters=self._letters.spelled(words), ends=self._letters.ends)
        return max(fit, -_NO_FIT)


class _WordsProcessor(Protocol):
    tokenizer: PreTrainedTokenizerBase
    audio_token_id: int

    def apply_transcription_request(
        self, sound: npt.NDArray[np.float32], *, language: SpokenLanguage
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


def _never_heard(tokens: Sequence[str], *, languages: Sequence[SpokenLanguage]) -> list[int]:
    return [
        place
        for place, letter in enumerate(tokens)
        if len(letter) == 1 and not may_be_heard(letter, languages=languages)
    ]


def _even(sound: torch.Tensor) -> torch.Tensor:
    return (sound - sound.mean()) / (sound.var(correction=0) + _LEVEL_GUARD).sqrt()


def _without(never: Sequence[int], chances: torch.Tensor) -> torch.Tensor:
    allowed = chances.clone()
    allowed[:, never] = -torch.inf
    return allowed


def _may_part(before: str, *, then: str) -> bool:
    return "\u1780" <= then <= "\u17b3" and not before.endswith(_KHMER_JOINS)


def _what_follows(so_far: Sequence[int], *, draft: Sequence[int]) -> Sequence[int]:
    changes = list(range(len(draft) + 1))
    for letter in so_far:
        before, changes = changes, [changes[0] + 1]
        for place, drafted in enumerate(draft, start=1):
            changes.append(min(before[place] + 1, changes[-1] + 1, before[place - 1] + (letter != drafted)))
    fewest = min(changes)
    return draft[max(place for place, needed in enumerate(changes) if needed == fewest) :]
