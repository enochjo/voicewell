import asyncio
from collections.abc import Callable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

import pytest
import torch
from transformers import OmniASRConfig, OmniASRCTCConfig, OmniASRForConditionalGeneration, OmniASRForCTC

from voicewell.session.ids import TurnId
from voicewell.session.listener import HeardAs
from voicewell.session.listener.speech_models import Llm, LoadedSpeechModels, WordsHeard
from voicewell.session.listener.speech_models.apple import AppleEncoder, AppleLlm
from voicewell.session.listener.speech_models.fake import Drafted, FakeSpeechModels
from voicewell.session.listener.speech_models.nvidia import NvidiaEncoder, NvidiaLlm
from voicewell.shared.languages import LanguageCode
from voicewell.shared.speech_models import Precision

CPU = torch.device("cpu")


async def does[A, B](work: Callable[[A], B], on: A) -> B:
    return await asyncio.to_thread(work, on)


def settled(models: FakeSpeechModels) -> WordsHeard | None:
    loaded = LoadedSpeechModels(models.encoder, models.llm, models.letters, does=does)
    return asyncio.run(loaded.settled(models.sounds))


def words_heard(models: FakeSpeechModels) -> WordsHeard:
    heard = settled(models)
    assert heard is not None
    return heard


def fittest(hearings: Sequence[HeardAs]) -> str:
    return max(hearings, key=lambda heard: heard.fit).words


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

        assert settled(models) is None

    def test_putting_letters_right_in_a_long_line_reads_little_of_it_again(self) -> None:
        said = "we will meet in the hall tomorrow and then we will eat before the train leaves for the coast"
        drafted = said.replace("will", "wil").replace("train", "trane")
        models = FakeSpeechModels(Drafted(drafted), llm_hears={"eng_Latn": said})

        assert fittest(words_heard(models).hearings) == said
        assert models.letters_read < 3 * len(said)

    def test_live_words_dont_wait_until_a_line_is_settled(self) -> None:
        models = FakeSpeechModels(Drafted("we wil eet"), llm_hears={"eng_Latn": "we will meet"})
        done = list[str]()

        async def both() -> None:
            one_at_a_time = ThreadPoolExecutor(max_workers=1)

            async def in_turn[A, B](work: Callable[[A], B], on: A) -> B:
                return await asyncio.get_running_loop().run_in_executor(one_at_a_time, work, on)

            loaded = LoadedSpeechModels(models.encoder, models.llm, models.letters, does=in_turn)

            async def settles() -> None:
                await loaded.settled(models.sounds)
                done.append("settled")

            async def shows_live() -> None:
                await in_turn(loaded.live, {TurnId(1): models.sounds[0]})
                done.append("live")

            await asyncio.gather(settles(), shows_live())

        asyncio.run(both())

        assert done == ["live", "settled"]

    def test_a_suggested_reading_is_judged_by_how_well_it_fits_the_sound(self) -> None:
        heard = words_heard(FakeSpeechModels(Drafted("we will meet"), llm_hears={"eng_Latn": "we will meet"}))

        async def judged() -> Sequence[HeardAs]:
            return await heard.judged([("eng_Latn", "We will meet."), ("eng_Latn", "We will eat.")])

        meet, eat = asyncio.run(judged())

        assert meet.words == "We will meet."
        assert meet.fit > eat.fit + 10


class TestLiveWords:
    def test_a_long_line_reads_whole_though_only_its_last_seconds_are_heard_again(self) -> None:
        said = "we will meet in the hall tomorrow and then we will eat before the train leaves for the coast"
        models = FakeSpeechModels(Drafted(said), llm_hears={})
        line = models.spoken(said)
        loaded = LoadedSpeechModels(models.hears_tones, models.llm, models.letters, does=does)
        turn = TurnId(1)

        shown = [loaded.live({turn: line[:until]})[turn] for until in (*range(16_000, len(line), 8_000), len(line))]

        assert shown[-1] == said
        assert max(models.seconds_heard) < len(line) / 16_000 / 2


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


ON_NVIDIA = partial(NvidiaLlm, precision="half", device=CPU)
ON_NVIDIA_IN_8_BITS = partial(NvidiaLlm, precision="8-bit", device=CPU)
ON_A_MAC_IN_HALF = partial(AppleLlm, precision="half")
ON_A_MAC_IN_8_BITS = partial(AppleLlm, precision="8-bit")
ON_A_MAC_IN_4_BITS = partial(AppleLlm, precision="4-bit")


class TestEachMachinesArithmetic:
    @pytest.mark.parametrize("precision", ["half", "8-bit", "4-bit"])
    @torch.inference_mode()
    def test_a_mac_hears_a_sound_as_nvidia_does(self, ctc_folder: str, precision: Precision) -> None:
        sound = a_sound(1.0)

        (on_nvidia,), (on_a_mac,) = (
            encoder([sound])
            for encoder in (
                NvidiaEncoder(ctc_folder, precision="half", device=CPU),
                AppleEncoder(ctc_folder, precision=precision),
            )
        )

        assert torch.allclose(on_a_mac, on_nvidia, atol=0.1)

    @pytest.mark.parametrize("loaded", [ON_A_MAC_IN_HALF, ON_A_MAC_IN_8_BITS, ON_A_MAC_IN_4_BITS])
    @torch.inference_mode()
    def test_a_mac_reads_after_a_sound_as_nvidia_does(self, llm_folder: str, loaded: Callable[[str], Llm]) -> None:
        on_nvidia, on_a_mac = (
            llm(llm_folder)(a_sound(1.0)).reads([5, 6, 7, 8]).comes_next for llm in (ON_NVIDIA, loaded)
        )

        assert torch.allclose(on_a_mac, on_nvidia, atol=0.1)

    @pytest.mark.parametrize(
        "loaded", [ON_NVIDIA, ON_NVIDIA_IN_8_BITS, ON_A_MAC_IN_HALF, ON_A_MAC_IN_8_BITS, ON_A_MAC_IN_4_BITS]
    )
    @torch.inference_mode()
    def test_going_back_to_a_letter_reads_on_as_if_the_rest_was_never_read(
        self, llm_folder: str, loaded: Callable[[str], Llm]
    ) -> None:
        heard = loaded(llm_folder)(a_sound(1.0))
        at_once = heard.reads([5, 6, 7, 8]).comes_next
        misread = heard.reads([5, 9, 10]).memory

        corrected = misread.without(last=2).reads([6, 7, 8]).comes_next

        assert torch.allclose(corrected, at_once[1:], atol=0.1)
        assert torch.equal(heard.reads([5, 6, 7, 8]).comes_next, at_once)
        assert not torch.allclose(misread.reads([6, 7, 8]).comes_next, at_once[1:], atol=0.1)
