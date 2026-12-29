import functools
from collections.abc import Callable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from typing import Protocol

import numpy as np
import numpy.typing as npt
import torch
from transformers import (
    AutoModelForCTC,
    AutoModelForMultimodalLM,
    AutoProcessor,
    BatchFeature,
    PreTrainedTokenizerBase,
)

from voicewell.session.listener import RATE, HeardAs, as_heard
from voicewell.shared.languages import SPEAKABLE, Language, may_be_heard

_CTC = "hf-audio/omniasr-ctc-3b-v2"
_CTC_REVISION = "e7483763385b84177e31d6c211ba6e95b3be1688"
_LLM = "hf-audio/omniasr-llm-1b-v2"
_LLM_REVISION = "c1cfc34cf1a37a0e984299d5f079cced85daea57"
_MOST_CORRECTIONS = 12
_THE_END = "</s>"
_NO_FIT = 10_000.0
_PRECISION = torch.bfloat16


@dataclass(frozen=True)
class WrittenIn:
    language: Language
    words: str


class SpeechModels:
    def __init__(self, device: torch.device) -> None:
        self._ctc = _Ctc(device)
        self._llm = _Llm(device)

    def live(self, sounds: Sequence[torch.Tensor]) -> list[str]:
        return self._ctc.written(self._ctc.chances(sounds))

    def settled(self, clearest_first: Sequence[torch.Tensor]) -> "WordsHeard":
        chances, *through_others = (self._ctc.chances([sound])[0] for sound in clearest_first)
        asked, drafts = self._llm.asked(clearest_first[0]), self._ctc.in_each_language(chances)
        said = [
            WrittenIn(language, words)
            for written in (
                drafts,
                self._llm.corrected(asked, drafts),
                *map(self._ctc.in_each_language, through_others),
            )
            for language, words in written.items()
            if as_heard(words)
        ]
        judged = functools.partial(self._judged, chances=chances, asked=asked)
        return WordsHeard(judged(said) if said else (), judged)

    @torch.inference_mode()
    def _judged(self, said: Sequence[WrittenIn], *, chances: torch.Tensor, asked: torch.Tensor) -> Sequence[HeardAs]:
        heard = [replace(each, words=as_heard(each.words)) for each in said]
        fits: list[float] = (
            (self._ctc.fits(chances, [each.words for each in heard]) + self._llm.fits(asked, heard)) / 2
        ).tolist()
        return [HeardAs(each.language, each.words, fit) for each, fit in zip(said, fits, strict=True)]


@dataclass(frozen=True)
class WordsHeard:
    hearings: Sequence[HeardAs]
    judged: Callable[[Sequence[WrittenIn]], Sequence[HeardAs]]


class _WordsProcessor(Protocol):
    tokenizer: PreTrainedTokenizerBase

    def __call__(self, sounds: Sequence[npt.NDArray[np.float32]], **_options: str | int | bool) -> BatchFeature: ...

    def apply_transcription_request(
        self, sounds: Sequence[npt.NDArray[np.float32]], *, language: Sequence[str]
    ) -> BatchFeature: ...


class _Ctc:
    def __init__(self, device: torch.device) -> None:
        self._device = device
        self._processor = _processor(_CTC, revision=_CTC_REVISION)
        self._model = AutoModelForCTC.from_pretrained(_CTC, revision=_CTC_REVISION, dtype=_PRECISION)
        self._model.to(device).eval()
        self._blank: int = self._model.config.blank_token_id
        self._silent: AbstractSet[int] = {*self._processor.tokenizer.all_special_ids, self._blank}
        self._letters: Sequence[str] = _letters(self._processor.tokenizer)
        self._places: Mapping[str, int] = _places(self._letters)
        self._never_heard: Sequence[int] = _never_heard(self._letters, languages=SPEAKABLE)
        self._never_in: Mapping[Language, Sequence[int]] = {
            language: _never_heard(self._letters, languages=(language,)) for language in SPEAKABLE
        }

    def written(self, chances: torch.Tensor) -> list[str]:
        return [self._likeliest(each, never=self._never_heard) for each in chances]

    def in_each_language(self, chances: torch.Tensor) -> dict[Language, str]:
        return {language: self._likeliest(chances, never=never) for language, never in self._never_in.items()}

    def fits(self, chances: torch.Tensor, said: Sequence[str]) -> torch.Tensor:
        allowed = chances.clone()
        allowed[:, self._never_heard] = -torch.inf
        spelled = [_spelled(words, self._places) for words in said]
        losses = torch.nn.functional.ctc_loss(
            allowed.log_softmax(dim=-1)[:, None].expand(-1, len(said), -1),
            torch.nn.utils.rnn.pad_sequence([torch.tensor(each) for each in spelled], batch_first=True).to(
                self._device
            ),
            torch.full((len(said),), len(chances)),
            torch.tensor([len(each) for each in spelled]),
            blank=self._blank,
            reduction="none",
        )
        return -losses.clamp(max=_NO_FIT).cpu()

    def chances(self, sounds: Sequence[torch.Tensor]) -> torch.Tensor:
        inputs = self._processor(
            [sound.numpy() for sound in sounds], sampling_rate=RATE, return_tensors="pt", padding=True
        )
        chances: torch.Tensor = self._model(**inputs.to(self._device, dtype=_PRECISION)).logits.float()
        return chances

    def _likeliest(self, chances: torch.Tensor, *, never: Sequence[int]) -> str:
        allowed = chances.clone()
        allowed[:, never] = -torch.inf
        tokens = torch.unique_consecutive(allowed.argmax(dim=-1)).tolist()
        return "".join(self._letters[token] for token in tokens if token not in self._silent).strip()


class _Llm:
    def __init__(self, device: torch.device) -> None:
        self._device = device
        self._processor = _processor(_LLM, revision=_LLM_REVISION)
        self._model = AutoModelForMultimodalLM.from_pretrained(_LLM, revision=_LLM_REVISION, dtype=_PRECISION)
        self._model.to(device).eval()
        letters = _letters(self._processor.tokenizer)
        self._places: Mapping[str, int] = _places(letters)
        ends = self._processor.tokenizer.convert_tokens_to_ids(_THE_END)
        assert isinstance(ends, int), "one token ends what is written"
        self._ends = ends
        self._letters: Sequence[str] = letters
        never_in = torch.zeros(len(SPEAKABLE), self._model.config.text_config.vocab_size, dtype=torch.bool)
        for row, language in enumerate(SPEAKABLE):
            never_in[row, _never_heard(letters, languages=(language,))] = True
        self._never_in = never_in.to(device)

    def asked(self, sound: torch.Tensor) -> torch.Tensor:
        inputs = self._processor.apply_transcription_request([sound.numpy()] * len(SPEAKABLE), language=list(SPEAKABLE))
        inputs = inputs.to(self._device, dtype=_PRECISION)
        places = inputs["input_ids"]
        heard = self._model.get_audio_features(inputs["input_values"][:1], inputs["padding_mask"][:1]).pooler_output
        asked: torch.Tensor = self._model.get_input_embeddings()(places)
        asked[places == self._model.config.audio_token_id] = heard.repeat(len(SPEAKABLE), 1).to(asked.dtype)
        return asked

    def corrected(self, asked: torch.Tensor, drafts: Mapping[Language, str]) -> dict[Language, str]:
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

    def fits(self, asked: torch.Tensor, said: Sequence[WrittenIn]) -> torch.Tensor:
        rows = [SPEAKABLE.index(each.language) for each in said]
        spelled = [_spelled(each.words, self._places) for each in said]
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


def _processor(model: str, *, revision: str) -> _WordsProcessor:
    read: Callable[[str], _WordsProcessor] = functools.partial(AutoProcessor.from_pretrained, revision=revision)
    return read(model)


def _letters(tokenizer: PreTrainedTokenizerBase) -> list[str]:
    letters = tokenizer.convert_ids_to_tokens(list(range(tokenizer.vocab_size)))
    assert isinstance(letters, list), "each of many tokens has its letters"
    return letters


def _never_heard(letters: Sequence[str], *, languages: Sequence[Language]) -> list[int]:
    return [
        token
        for token, letter in enumerate(letters)
        if len(letter) == 1 and not may_be_heard(letter, languages=languages)
    ]
