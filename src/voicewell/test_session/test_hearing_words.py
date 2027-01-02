import asyncio
from collections.abc import Callable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

import pytest
import torch
from transformers import OmniASRConfig, OmniASRCTCConfig, OmniASRForConditionalGeneration, OmniASRForCTC

from voicewell.session.ids import PhraseId
from voicewell.session.listener import LONGEST_STRETCH_SECONDS, HeardAs
from voicewell.session.listener.speech_models import Llm, LoadedSpeechModels, Memory, WordsHeard
from voicewell.session.listener.speech_models.apple import AppleEncoder, AppleLlm
from voicewell.session.listener.speech_models.fake import Drafted, FakeSpeechModels
from voicewell.session.listener.speech_models.nvidia import NvidiaEncoder, NvidiaLlm
from voicewell.shared.languages import LanguageCode, SpokenLanguage
from voicewell.shared.speech_models import Precision

CPU = torch.device("cpu")


async def does[A, B](work: Callable[[A], B], on: A) -> B:
    return await asyncio.to_thread(work, on)


def settled(models: FakeSpeechModels, *, at_once: int) -> WordsHeard | None:
    loaded = LoadedSpeechModels(models.encoder, models.llm, models.letters, does=does, at_once=at_once)
    return asyncio.run(loaded.settled(models.sounds))


def words_heard(models: FakeSpeechModels, *, at_once: int = 1) -> WordsHeard:
    heard = settled(models, at_once=at_once)
    assert heard is not None
    return heard


async def judged(models: FakeSpeechModels, said: Sequence[tuple[SpokenLanguage, str]]) -> Sequence[HeardAs]:
    loaded = LoadedSpeechModels(models.encoder, models.llm, models.letters, does=does, at_once=1)
    heard = await loaded.settled(models.sounds)
    assert heard is not None
    return await heard.judged(said)


def doubted(heard: HeardAs) -> list[str]:
    return [part.says for part in heard.says if part.in_doubt]


def fittest(hearings: Sequence[HeardAs]) -> str:
    return max(hearings, key=lambda heard: heard.fit).words


def fit_of(words: str, hearings: Sequence[HeardAs]) -> float:
    return next(heard.fit for heard in hearings if heard.words == words)


class TestSettlingOnWords:
    @pytest.mark.parametrize(
        ("drafted", "said"),
        [
            ("we will eat in the hall", "we will meet in the hall"),
            ("we will meat in the hole tomorow", "we will meet in the hall tomorrow"),
            ("shall we start start", "shall we start"),
        ],
    )
    def test_what_the_first_model_misheard_the_second_puts_right(self, drafted: str, said: str) -> None:
        heard = words_heard(FakeSpeechModels(Drafted(drafted), llm_hears={"eng_Latn": said}))

        assert fittest(heard.hearings) == said

    @pytest.mark.parametrize(("less_sure_by", "languages"), [(0.5, {"eng_Latn", "kor_Hang"}), (15.0, {"eng_Latn"})])
    def test_a_language_that_hardly_fits_the_sound_isnt_offered(
        self, less_sure_by: float, languages: AbstractSet[LanguageCode]
    ) -> None:
        drafted = Drafted("i am sorry", less_sure_of={"아이 앰 쏘리요": less_sure_by})

        heard = words_heard(FakeSpeechModels(drafted, llm_hears={"eng_Latn": "i am sorry", "kor_Hang": "아이 앰 쏘리"}))

        assert {hearing.language for hearing in heard.hearings} == languages
        assert fittest(heard.hearings) == "i am sorry"

    @pytest.mark.parametrize("drafted", ["we will", ""])
    def test_words_that_only_another_phone_caught_are_offered_too(self, drafted: str) -> None:
        models = FakeSpeechModels(Drafted(drafted), Drafted("we will meet"), llm_hears={"eng_Latn": "we will meat"})

        assert "we will meet" in [hearing.words for hearing in words_heard(models).hearings]

    def test_nothing_is_made_up_where_the_first_model_hears_nothing(self) -> None:
        models = FakeSpeechModels(Drafted(""), llm_hears={"eng_Latn": "thank you"})

        assert settled(models, at_once=1) is None

    def test_putting_letters_right_in_a_long_line_reads_little_of_it_again(self) -> None:
        said = "we will meet in the hall tomorrow and then we will eat before the train leaves for the coast"
        drafted = said.replace("will", "wil").replace("train", "trane")
        models = FakeSpeechModels(Drafted(drafted), llm_hears={"eng_Latn": said})

        assert fittest(words_heard(models).hearings) == said
        assert models.letters_read < 3 * len(said)

    @pytest.mark.parametrize("drafted", ["we will meet in the hall", "we wil eet in the hal"])
    def test_the_second_models_doubt_counts_for_every_letter_though_some_were_put_right(self, drafted: str) -> None:
        said = "we will meet in the hall"

        sure, unsure = (
            words_heard(FakeSpeechModels(Drafted(drafted), llm_hears={"eng_Latn": said}, llm_is_sure=sureness))
            for sureness in (20.0, 5.0)
        )

        assert fit_of(said, sure.hearings) - fit_of(said, unsure.hearings) == pytest.approx(1.13, abs=0.01)

    @pytest.mark.parametrize(
        ("drafted", "said", "in_doubt"),
        [
            ("we will meet", "we will meet", []),
            ("we will meat", "we will meet", ["meet"]),
            ("don't eat it", "don't meet it", ["meet"]),
            ("ខ្ញុំទៅសាលា", "ខ្ញុំមកសាលា", ["មក"]),
        ],
    )
    def test_only_a_word_the_models_hear_apart_is_in_doubt(
        self, drafted: str, said: str, in_doubt: Sequence[str]
    ) -> None:
        language: SpokenLanguage = "eng_Latn" if said.isascii() else "khm_Khmr"

        heard = words_heard(FakeSpeechModels(Drafted(drafted), llm_hears={language: said}))

        assert next(doubted(each) for each in heard.hearings if each.words == said) == in_doubt

    def test_a_reading_with_a_letter_no_language_uses_fits_badly_and_the_others_are_still_judged(self) -> None:
        models = FakeSpeechModels(
            Drafted("i met soren today", {"ø": 25.0}), llm_hears={"eng_Latn": "i met soren today"}
        )
        readings: list[tuple[SpokenLanguage, str]] = [
            ("eng_Latn", "I met Soren today."),
            ("eng_Latn", "I met Søren today."),
        ]

        good, odd = asyncio.run(judged(models, readings))

        assert good.fit > odd.fit
        assert doubted(good) == []
        assert doubted(odd) == ["Søren"]

    def test_live_words_dont_wait_until_a_line_is_settled(self) -> None:
        models = FakeSpeechModels(Drafted("we wil eet"), llm_hears={"eng_Latn": "we will meet"})
        done = list[str]()

        async def both() -> None:
            one_at_a_time = ThreadPoolExecutor(max_workers=1)

            async def in_turn[A, B](work: Callable[[A], B], on: A) -> B:
                return await asyncio.get_running_loop().run_in_executor(one_at_a_time, work, on)

            loaded = LoadedSpeechModels(models.encoder, models.llm, models.letters, does=in_turn, at_once=1)

            async def settles() -> None:
                await loaded.settled(models.sounds)
                done.append("settled")

            async def shows_live() -> None:
                await in_turn(loaded.live, {PhraseId(1): models.sounds[0]})
                done.append("live")

            await asyncio.gather(settles(), shows_live())

        asyncio.run(both())

        assert done == ["live", "settled"]

    def test_readings_taken_side_by_side_settle_as_they_do_one_by_one(self) -> None:
        drafted = Drafted("i an sorri", less_sure_of={"아이 앰 쏘리요": 0.5})
        said: Mapping[SpokenLanguage, str] = {"eng_Latn": "i am sorry", "kor_Hang": "아이 앰 쏘리"}

        short, long = (
            words_heard(FakeSpeechModels(drafted, Drafted("i am"), llm_hears=said), at_once=at_once).hearings
            for at_once in (1, 3)
        )

        assert {"i am sorry", "아이 앰 쏘리", "i am"} <= {hearing.words for hearing in long}
        assert [hearing.words for hearing in long] == [hearing.words for hearing in short]
        assert [hearing.fit for hearing in long] == pytest.approx([hearing.fit for hearing in short])

    def test_a_suggested_reading_is_judged_by_how_well_it_fits_the_sound(self) -> None:
        heard = words_heard(FakeSpeechModels(Drafted("we will meet"), llm_hears={"eng_Latn": "we will meet"}))

        async def judged() -> Sequence[HeardAs]:
            return await heard.judged([("eng_Latn", "We will meet."), ("eng_Latn", "We will eat.")])

        meet, eat = asyncio.run(judged())

        assert meet.words == "We will meet."
        assert meet.fit > eat.fit + 10

    def test_judging_a_reading_that_only_ends_differently_reads_only_its_end(self) -> None:
        said = "we will eat before the train leaves for the coast"
        models = FakeSpeechModels(Drafted(said), llm_hears={"eng_Latn": said})
        heard = words_heard(models)
        read_before = models.letters_read

        async def judged() -> Sequence[HeardAs]:
            return await heard.judged([("eng_Latn", "We will eat before the train leaves for the boats.")])

        asyncio.run(judged())

        assert 0 < models.letters_read - read_before <= len("boats")


VOCABULARY = 64
EARS: Mapping[str, object] = {
    "hidden_size": 128,
    "intermediate_size": 128,
    "num_attention_heads": 2,
    "num_hidden_layers": 2,
    "conv_dim": [64] * 7,
    "num_conv_pos_embeddings": 16,
    "num_conv_pos_embedding_groups": 2,
}
READER: Mapping[str, object] = {
    "model_type": "llama",
    "vocab_size": VOCABULARY,
    "hidden_size": 128,
    "intermediate_size": 128,
    "num_attention_heads": 2,
    "num_key_value_heads": 2,
    "head_dim": 64,
    "num_hidden_layers": 2,
}


def with_weights_that_4_bits_hold_exactly(model: OmniASRForCTC | OmniASRForConditionalGeneration, folder: Path) -> str:
    chosen = torch.Generator().manual_seed(0)
    for layer in model.modules():
        if isinstance(layer, torch.nn.Linear):
            steps = torch.randint(-8, 8, layer.weight.shape, generator=chosen)
            steps[:, ::64], steps[:, 1::64] = -8, 7
            layer.weight.data = steps / 64
    model.save_pretrained(folder)
    return str(folder)


@pytest.fixture
def ctc_folder(tmp_path: Path) -> str:
    torch.manual_seed(0)
    config = OmniASRCTCConfig(audio_config=dict(EARS), vocab_size=VOCABULARY)
    return with_weights_that_4_bits_hold_exactly(OmniASRForCTC(config), tmp_path)


@pytest.fixture
def llm_folder(tmp_path: Path) -> str:
    torch.manual_seed(0)
    config = OmniASRConfig(audio_config=dict(EARS), text_config=dict(READER))
    return with_weights_that_4_bits_hold_exactly(OmniASRForConditionalGeneration(config), tmp_path)


def a_sound(seconds: float) -> torch.Tensor:
    return torch.randn(int(seconds * 16_000), generator=torch.Generator().manual_seed(1))


def read_in_bits(heard: Memory, bits: Sequence[int], *, between: Callable[[], object] = lambda: None) -> torch.Tensor:
    text, so_far, read = [5 + place % 7 for place in range(sum(bits))], 0, list[torch.Tensor]()
    for letters in bits:
        between()
        read += heard.reads([text[: so_far + letters]], after=so_far)
        so_far += letters
    return torch.cat(read)


ON_NVIDIA = partial(NvidiaLlm, precision="half", device=CPU)
ON_NVIDIA_IN_8_BITS = partial(NvidiaLlm, precision="8-bit", device=CPU)
ON_A_MAC_IN_HALF = partial(AppleLlm, precision="half")
ON_A_MAC_IN_8_BITS = partial(AppleLlm, precision="8-bit")
ON_A_MAC_IN_4_BITS = partial(AppleLlm, precision="4-bit")


class TestEachMachinesArithmetic:
    @pytest.mark.parametrize("precision", ["half", "8-bit", "4-bit"])
    @torch.inference_mode()
    def test_a_mac_hears_a_sound_as_nvidia_does(self, ctc_folder: str, precision: Precision) -> None:
        sound = a_sound(1.3)

        (on_nvidia,), (on_a_mac,) = (
            encoder([sound])
            for encoder in (
                NvidiaEncoder(ctc_folder, precision="half", device=CPU),
                AppleEncoder(ctc_folder, precision=precision),
            )
        )

        assert torch.allclose(on_a_mac, on_nvidia, atol=0.1)

    @pytest.mark.parametrize("seconds", [(0.7, 1.0, 1.3, 0.9), (0.7, 1.0, LONGEST_STRETCH_SECONDS + 1, 1.3)])
    @torch.inference_mode()
    def test_sounds_heard_together_are_heard_as_a_mac_hears_them_one_by_one(
        self, ctc_folder: str, seconds: Sequence[float]
    ) -> None:
        sounds = [*map(a_sound, seconds)]

        together = NvidiaEncoder(ctc_folder, precision="half", device=CPU)(sounds)

        one_by_one = AppleEncoder(ctc_folder, precision="half")(sounds)
        assert [heard.shape for heard in together] == [heard.shape for heard in one_by_one]
        assert all(torch.allclose(*heard, atol=0.1) for heard in zip(together, one_by_one, strict=True))

    @pytest.mark.parametrize("loaded", [ON_A_MAC_IN_HALF, ON_A_MAC_IN_8_BITS, ON_A_MAC_IN_4_BITS])
    @torch.inference_mode()
    def test_a_mac_reads_after_a_sound_as_nvidia_does(self, llm_folder: str, loaded: Callable[[str], Llm]) -> None:
        (on_nvidia,), (on_a_mac,) = (
            llm(llm_folder)(a_sound(1.3)).reads([[5, 6, 7, 8]], after=0) for llm in (ON_NVIDIA, loaded)
        )

        assert torch.allclose(on_a_mac, on_nvidia, atol=0.1)

    @pytest.mark.parametrize(
        "loaded", [ON_NVIDIA, ON_NVIDIA_IN_8_BITS, ON_A_MAC_IN_HALF, ON_A_MAC_IN_8_BITS, ON_A_MAC_IN_4_BITS]
    )
    @torch.inference_mode()
    def test_going_back_to_a_letter_reads_on_as_if_the_rest_was_never_read(
        self, llm_folder: str, loaded: Callable[[str], Llm]
    ) -> None:
        (at_once,) = loaded(llm_folder)(a_sound(1.0)).reads([[5, 6, 7, 8]], after=0)
        heard = loaded(llm_folder)(a_sound(1.0))
        (misread,) = heard.reads([[5, 9, 10, 7]], after=0)

        (corrected,) = heard.reads([[5, 6, 7, 8]], after=1)

        assert torch.allclose(corrected, at_once[1:], atol=0.1)
        assert not torch.allclose(misread[1:], at_once[1:], atol=0.1)

    @pytest.mark.parametrize("bits", [(40, 40), (100,) * 11])
    @torch.inference_mode()
    def test_a_text_read_in_turns_with_another_sounds_is_read_as_if_at_once(
        self, llm_folder: str, bits: Sequence[int]
    ) -> None:
        llm = ON_NVIDIA(llm_folder)
        other = llm(a_sound(2.0))

        in_turns = read_in_bits(llm(a_sound(1.3)), bits, between=lambda: other.reads([[5, 6], [7]], after=0))

        at_once = read_in_bits(ON_NVIDIA(llm_folder)(a_sound(1.3)), [sum(bits)])
        assert torch.allclose(in_turns, at_once, atol=0.1)

    @torch.inference_mode()
    def test_a_text_goes_on_after_a_bit_too_long_to_be_recorded(self, llm_folder: str) -> None:
        in_bits, at_once = (read_in_bits(ON_NVIDIA(llm_folder)(a_sound(1.3)), bits) for bits in ([40, 160, 40], [240]))

        assert torch.allclose(in_bits, at_once, atol=0.1)

    @pytest.mark.parametrize("loaded", [ON_NVIDIA, ON_A_MAC_IN_HALF])
    @torch.inference_mode()
    def test_what_is_read_beside_something_longer_is_read_as_if_alone(
        self, llm_folder: str, loaded: Callable[[str], Llm]
    ) -> None:
        (first,), (second,) = (
            loaded(llm_folder)(a_sound(1.0)).reads([row], after=0) for row in ([5, 6, 7], [5, 9, 10, 11, 12])
        )
        heard = loaded(llm_folder)(a_sound(1.0))
        heard.reads([[5, 6], [5, 9, 9, 9]], after=0)

        beside = heard.reads([[5, 6, 7], [5, 9, 10, 11, 12]], after=1)

        assert torch.allclose(beside[0], first[1:], atol=0.1)
        assert torch.allclose(beside[1], second[1:], atol=0.1)
