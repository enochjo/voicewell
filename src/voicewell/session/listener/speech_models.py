import functools
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, override

import numpy as np
import numpy.typing as npt
import torch
from transformers import (
    AutoConfig,
    AutoModelForCTC,
    AutoModelForMultimodalLM,
    AutoProcessor,
    BatchFeature,
    PreTrainedTokenizerBase,
)

from voicewell.session.listener import RATE, HeardAs, as_heard
from voicewell.session.listener.eight_bits import put_in_eight_bits
from voicewell.session.listener.gpu import Gpu
from voicewell.session.listener.model_files import model_folder
from voicewell.shared.languages import SPEAKABLE, LanguageCode, may_be_heard
from voicewell.shared.speech_models import CTC, CTC_LOSES_CLEAN_SOUND, LLM, Precision, SpeechModel, SpeechModels

if TYPE_CHECKING:
    from voicewell.session.listener.apple import Heard

_MOST_CORRECTIONS = 12
_HISS = 0.01
_THE_END = "</s>"
_NO_FIT = 10_000.0
_HOPELESSLY_WORSE = 100.0
_HALF_PRECISION = torch.bfloat16

type _WrittenIn = tuple[LanguageCode, str]


def speech_models_on(gpu: Gpu, models: SpeechModels, precision: Precision) -> "LoadedSpeechModels | _OnApple":
    return _OnApple(models, gpu) if gpu.falls_behind else LoadedSpeechModels(models, precision, gpu)


class LoadedSpeechModels:
    def __init__(self, models: SpeechModels, precision: Precision, gpu: Gpu) -> None:
        self._ctc = _Ctc(CTC[models.ctc], precision, gpu, loses_clean_sound=models.ctc in CTC_LOSES_CLEAN_SOUND)
        self._llm = _Llm(LLM[models.llm], precision, gpu)

    def live(self, sounds: Sequence[torch.Tensor]) -> list[str]:
        return self._ctc.written(self._ctc.chances(sounds))

    def settled(self, clearest_first: Sequence[torch.Tensor]) -> "WordsHeard":
        chances, *through_others = (self._ctc.chances([sound])[0] for sound in clearest_first)
        asked, drafts = self._llm.asked(clearest_first[0]), self._ctc.in_each_language(chances)
        said = [
            (language, words)
            for written in (
                drafts,
                {} if self._ctc.nothing_was_said(drafts) else self._llm.corrected(asked, drafts),
                *map(self._ctc.in_each_language, through_others),
            )
            for language, words in written.items()
            if as_heard(words)
        ]
        judged = functools.partial(self._judged, chances=chances, asked=asked)
        return WordsHeard(judged(said) if said else (), judged)

    @torch.inference_mode()
    def _judged(self, said: Sequence[_WrittenIn], *, chances: torch.Tensor, asked: torch.Tensor) -> Sequence[HeardAs]:
        heard = [(language, as_heard(words)) for language, words in said]
        fits: list[float] = (
            (self._ctc.fits(chances, [words for _, words in heard]) + self._llm.fits(asked, heard)) / 2
        ).tolist()
        return [HeardAs(language, words, fit) for (language, words), fit in zip(said, fits, strict=True)]


@dataclass(frozen=True)
class WordsHeard:
    hearings: Sequence[HeardAs]
    judged: Callable[[Sequence[_WrittenIn]], Sequence[HeardAs]]


class _OnApple:
    def __init__(self, models: SpeechModels, gpu: Gpu) -> None:
        self._ctc = _AppleCtc(CTC[models.ctc], gpu, loses_clean_sound=models.ctc in CTC_LOSES_CLEAN_SOUND)
        self._llm = _CorrectsOnApple(LLM[models.llm])

    def live(self, sounds: Sequence[torch.Tensor]) -> list[str]:
        return [self._ctc.written(self._ctc.chances([sound]))[0] for sound in sounds]

    def settled(self, clearest_first: Sequence[torch.Tensor]) -> "WordsHeard":
        chances, *through_others = (self._ctc.chances([sound])[0] for sound in clearest_first)
        drafts = self._ctc.in_each_language(chances)
        languages = self._likely(chances, drafts)
        asked = self._llm.asked(clearest_first[0], languages)
        said = {
            (language, words): None
            for written in (
                drafts,
                {} if self._ctc.nothing_was_said(drafts) else self._llm.corrected(asked, drafts),
                *map(self._ctc.in_each_language, through_others),
            )
            for language, words in written.items()
            if language in asked and as_heard(words)
        }
        judged = functools.partial(self._judged, chances=chances, asked=asked)
        return WordsHeard(judged([*said]) if said else (), judged)

    def _likely(self, chances: torch.Tensor, drafts: Mapping[LanguageCode, str]) -> Sequence[LanguageCode]:
        heard = {language: words for language, draft in drafts.items() if (words := as_heard(draft))}
        if not heard:
            return SPEAKABLE
        fits = dict(zip(heard, self._ctc.fits(chances, [*heard.values()]).tolist(), strict=True))
        return [language for language, fit in fits.items() if fit > max(fits.values()) - _HOPELESSLY_WORSE]

    @torch.inference_mode()
    def _judged(
        self, said: Sequence[_WrittenIn], *, chances: torch.Tensor, asked: "Mapping[LanguageCode, Heard]"
    ) -> Sequence[HeardAs]:
        heard = [(language, as_heard(words)) for language, words in said]
        by_ctc = self._ctc.fits(chances, [words for _, words in heard]).tolist()
        by_llm = [self._llm.fit(asked[language], words) for language, words in heard]
        return [
            HeardAs(language, words, (one + other) / 2)
            for (language, words), one, other in zip(said, by_ctc, by_llm, strict=True)
        ]


class _WordsProcessor(Protocol):
    tokenizer: PreTrainedTokenizerBase

    def __call__(self, sounds: Sequence[npt.NDArray[np.float32]], **_options: str | int | bool) -> BatchFeature: ...

    def apply_transcription_request(
        self, sounds: Sequence[npt.NDArray[np.float32]], *, language: Sequence[str]
    ) -> BatchFeature: ...


class _Letters(ABC):
    def __init__(self, folder: str, *, on: torch.device, scores: torch.device, loses_clean_sound: bool) -> None:
        self._device, self._scores = on, scores
        self._processor = _processor(folder)
        self._loses_clean_sound = loses_clean_sound
        self._blank: int = AutoConfig.from_pretrained(folder).blank_token_id
        self._silent = {*self._processor.tokenizer.all_special_ids, self._blank}
        self._letters = _letters(self._processor.tokenizer)
        self._places = _places(self._letters)
        self._never_heard = _never_heard(self._letters, languages=SPEAKABLE)
        self._never_in = {language: _never_heard(self._letters, languages=(language,)) for language in SPEAKABLE}

    def written(self, chances: torch.Tensor) -> list[str]:
        return [self._likeliest(each, never=self._never_heard) for each in chances]

    def in_each_language(self, chances: torch.Tensor) -> dict[LanguageCode, str]:
        return {language: self._likeliest(chances, never=never) for language, never in self._never_in.items()}

    def nothing_was_said(self, drafts: Mapping[LanguageCode, str]) -> bool:
        return self._loses_clean_sound and not any(map(as_heard, drafts.values()))

    def fits(self, chances: torch.Tensor, said: Sequence[str]) -> torch.Tensor:
        allowed = chances.clone()
        allowed[:, self._never_heard] = -torch.inf
        spelled = [_spelled(words, self._places) for words in said]
        losses = torch.nn.functional.ctc_loss(
            allowed.log_softmax(dim=-1).to(self._scores)[:, None].expand(-1, len(said), -1),
            torch.nn.utils.rnn.pad_sequence([torch.tensor(each) for each in spelled], batch_first=True).to(
                self._scores
            ),
            torch.full((len(said),), len(chances)),
            torch.tensor([len(each) for each in spelled]),
            blank=self._blank,
            reduction="none",
        )
        return -losses.clamp(max=_NO_FIT).cpu()

    def chances(self, sounds: Sequence[torch.Tensor]) -> torch.Tensor:
        if not self._loses_clean_sound:
            return self._heard(sounds)
        as_is, hissing = self._heard([*sounds, *map(_with_hiss, sounds)]).chunk(2)
        fuller = [
            _letters_in(with_hiss) > _letters_in(without)
            for with_hiss, without in zip(self.written(hissing), self.written(as_is), strict=True)
        ]
        return torch.where(torch.tensor(fuller, device=self._device)[:, None, None], hissing, as_is)

    @abstractmethod
    def _heard(self, sounds: Sequence[torch.Tensor]) -> torch.Tensor: ...

    def _likeliest(self, chances: torch.Tensor, *, never: Sequence[int]) -> str:
        allowed = chances.clone()
        allowed[:, never] = -torch.inf
        tokens = torch.unique_consecutive(allowed.argmax(dim=-1)).tolist()
        return "".join(self._letters[token] for token in tokens if token not in self._silent).strip()


class _Ctc(_Letters):
    def __init__(self, model: SpeechModel, precision: Precision, gpu: Gpu, *, loses_clean_sound: bool) -> None:
        folder = model_folder(model.name, revision=model.revision)
        super().__init__(folder, on=gpu.device, scores=gpu.scores_ctc, loses_clean_sound=loses_clean_sound)
        self._model = AutoModelForCTC.from_pretrained(
            folder, local_files_only=True, dtype=_HALF_PRECISION, attn_implementation=gpu.attention
        )
        _put_on(gpu, self._model, precision)

    @override
    def _heard(self, sounds: Sequence[torch.Tensor]) -> torch.Tensor:
        inputs = self._processor(
            [sound.numpy() for sound in sounds], sampling_rate=RATE, return_tensors="pt", padding=True
        )
        chances: torch.Tensor = self._model(**inputs.to(self._device, dtype=_HALF_PRECISION)).logits.float()
        return chances


class _AppleCtc(_Letters):
    def __init__(self, model: SpeechModel, gpu: Gpu, *, loses_clean_sound: bool) -> None:
        from voicewell.session.listener.apple import AppleEncoder

        folder = model_folder(model.name, revision=model.revision)
        super().__init__(folder, on=gpu.scores_ctc, scores=gpu.scores_ctc, loses_clean_sound=loses_clean_sound)
        self._encoder = AppleEncoder(folder)

    @override
    def _heard(self, sounds: Sequence[torch.Tensor]) -> torch.Tensor:
        return torch.stack(self._encoder(sounds))


class _CorrectsOnApple:
    def __init__(self, model: SpeechModel) -> None:
        from voicewell.session.listener.apple import AppleLlm

        folder = model_folder(model.name, revision=model.revision)
        self._processor = _processor(folder)
        letters = _letters(self._processor.tokenizer)
        self._letters, self._places = letters, _places(letters)
        ends = self._processor.tokenizer.convert_tokens_to_ids(_THE_END)
        assert isinstance(ends, int), "one token ends what is written"
        never_in = {language: _never_heard(letters, languages=(language,)) for language in SPEAKABLE}
        self._model = AppleLlm(folder, never_in=never_in, ends=ends)

    def asked(self, sound: torch.Tensor, languages: Sequence[LanguageCode]) -> "Mapping[LanguageCode, Heard]":
        prompts = self._processor.apply_transcription_request([sound.numpy()] * len(languages), language=languages)
        return dict(zip(languages, self._model.heard(sound, prompts["input_ids"].tolist()), strict=True))

    def corrected(
        self, asked: "Mapping[LanguageCode, Heard]", drafts: Mapping[LanguageCode, str]
    ) -> dict[LanguageCode, str]:
        return {language: self._corrected(heard, drafts[language], language) for language, heard in asked.items()}

    def _corrected(self, heard: "Heard", draft: str, language: LanguageCode) -> str:
        first = _spelled(draft, self._places)
        follows = functools.partial(_what_follows, draft=first)
        written = self._model.corrected(heard, first, language, most=_MOST_CORRECTIONS, follows=follows)
        return "".join(self._letters[letter] for letter in written).strip()

    def fit(self, heard: "Heard", words: str) -> float:
        return max(self._model.fit(heard, _spelled(words, self._places)), -_NO_FIT)


class _Llm:
    def __init__(self, model: SpeechModel, precision: Precision, gpu: Gpu) -> None:
        self._device = gpu.device
        folder = model_folder(model.name, revision=model.revision)
        self._processor = _processor(folder)
        self._model = AutoModelForMultimodalLM.from_pretrained(
            folder, local_files_only=True, dtype=_HALF_PRECISION, attn_implementation=gpu.attention
        )
        _put_on(gpu, self._model, precision)
        letters = _letters(self._processor.tokenizer)
        self._places = _places(letters)
        ends = self._processor.tokenizer.convert_tokens_to_ids(_THE_END)
        assert isinstance(ends, int), "one token ends what is written"
        self._ends = ends
        self._letters = letters
        self._never_in = torch.zeros(len(SPEAKABLE), self._model.config.text_config.vocab_size, dtype=torch.bool)
        for row, language in enumerate(SPEAKABLE):
            self._never_in[row, _never_heard(letters, languages=(language,))] = True
        self._never_in = self._never_in.to(gpu.device)

    def asked(self, sound: torch.Tensor) -> torch.Tensor:
        inputs = self._processor.apply_transcription_request([sound.numpy()] * len(SPEAKABLE), language=list(SPEAKABLE))
        inputs = inputs.to(self._device, dtype=_HALF_PRECISION)
        places = inputs["input_ids"]
        heard = self._model.get_audio_features(inputs["input_values"][:1], inputs["padding_mask"][:1]).pooler_output
        asked: torch.Tensor = self._model.get_input_embeddings()(places)
        asked[places == self._model.config.audio_token_id] = heard.repeat(len(SPEAKABLE), 1).to(asked.dtype)
        return asked

    def corrected(self, asked: torch.Tensor, drafts: Mapping[LanguageCode, str]) -> dict[LanguageCode, str]:
        first = [_spelled(drafts[language], self._places) for language in SPEAKABLE]
        written, unfinished = [list(each) for each in first], set(range(len(first)))
        for _ in range(_MOST_CORRECTIONS):
            rows = sorted(unfinished)
            if not rows:
                break
            chances = self._chances(asked[rows], [written[row] for row in rows])
            chances.masked_fill_(self._never_in[rows][:, None], -torch.inf)
            for row, likeliest in zip(rows, chances.argmax(dim=-1).tolist(), strict=True):
                draft = [*written[row], self._ends]
                agreed = next((n for n, letter in enumerate(draft) if likeliest[n] != letter), None)
                if agreed is None:
                    unfinished.discard(row)
                elif likeliest[agreed] == self._ends:
                    written[row] = written[row][:agreed]
                    unfinished.discard(row)
                else:
                    so_far = [*written[row][:agreed], likeliest[agreed]]
                    written[row] = [*so_far, *_what_follows(so_far, draft=first[row])]
        words = ["".join(self._letters[letter] for letter in each).strip() for each in written]
        return dict(zip(SPEAKABLE, words, strict=True))

    def fits(self, asked: torch.Tensor, said: Sequence[_WrittenIn]) -> torch.Tensor:
        rows = [SPEAKABLE.index(language) for language, _ in said]
        spelled = [_spelled(words, self._places) for _, words in said]
        chances = self._chances(asked[rows], spelled)
        ends = torch.tensor([len(each) for each in spelled], device=self._device)
        words = torch.nn.utils.rnn.pad_sequence(
            [torch.tensor([*each, self._ends]) for each in spelled], batch_first=True
        )
        each_letter = chances.gather(-1, words.to(self._device)[..., None])[..., 0]
        is_said = torch.arange(words.shape[1], device=self._device)[None] <= ends[:, None]
        fits: torch.Tensor = (each_letter * is_said).sum(dim=1).clamp(min=-_NO_FIT).cpu()
        return fits

    def _chances(self, asked: torch.Tensor, spelled: Sequence[Sequence[int]]) -> torch.Tensor:
        words = torch.nn.utils.rnn.pad_sequence([torch.tensor(each) for each in spelled], batch_first=True)
        lengths = torch.tensor([len(each) for each in spelled], device=self._device)
        heard = torch.cat([asked, self._model.get_input_embeddings()(words.to(self._device))], dim=1)
        is_there = torch.arange(heard.shape[1], device=self._device)[None] < asked.shape[1] + lengths[:, None]
        logits = self._model(
            inputs_embeds=heard,
            attention_mask=is_there.long(),
            use_cache=False,
            logits_to_keep=words.shape[1] + 1,
        ).logits
        chances: torch.Tensor = logits.float().log_softmax(dim=-1)
        return chances


def _put_on(gpu: Gpu, model: torch.nn.Module, precision: Precision) -> None:
    if precision == "8-bit":
        put_in_eight_bits(model)
    model.to(gpu.device).eval()


def _with_hiss(sound: torch.Tensor) -> torch.Tensor:
    return sound + _HISS * torch.randn(len(sound), generator=torch.Generator().manual_seed(0))


def _letters_in(words: str) -> int:
    return len("".join(words.split()))


def _what_follows(so_far: Sequence[int], *, draft: Sequence[int]) -> Sequence[int]:
    changes = list(range(len(draft) + 1))
    for letter in so_far:
        before, changes = changes, [changes[0] + 1]
        for place, drafted in enumerate(draft, start=1):
            changes.append(min(before[place] + 1, changes[-1] + 1, before[place - 1] + (letter != drafted)))
    fewest = min(changes)
    return draft[max(place for place, needed in enumerate(changes) if needed == fewest) :]


def _places(letters: Sequence[str]) -> dict[str, int]:
    return {letter: place for place, letter in enumerate(letters) if len(letter) == 1}


def _spelled(words: str, places: Mapping[str, int]) -> list[int]:
    return [places[letter] for letter in words if letter in places] or [places[" "]]


def _processor(folder: str) -> _WordsProcessor:
    read: Callable[[str], _WordsProcessor] = AutoProcessor.from_pretrained
    return read(folder)


def _letters(tokenizer: PreTrainedTokenizerBase) -> list[str]:
    letters = tokenizer.convert_ids_to_tokens(list(range(tokenizer.vocab_size)))
    assert isinstance(letters, list), "each of many tokens has its letters"
    return letters


def _never_heard(letters: Sequence[str], *, languages: Sequence[LanguageCode]) -> list[int]:
    return [
        token
        for token, letter in enumerate(letters)
        if len(letter) == 1 and not may_be_heard(letter, languages=languages)
    ]
