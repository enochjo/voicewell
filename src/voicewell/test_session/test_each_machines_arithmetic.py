from collections.abc import Callable, Mapping, Sequence
from functools import partial
from pathlib import Path

import pytest
import torch
from transformers import (
    Nemotron3DiarizationConfig,
    Nemotron3DiarizationForAudioFrameClassification,
    OmniASRConfig,
    OmniASRCTCConfig,
    OmniASRForConditionalGeneration,
    OmniASRForCTC,
)

from voicewell.session.listener import LONGEST_STRETCH_SECONDS
from voicewell.session.listener.apple import AppleDiarizer, AppleEncoder, AppleLlm, AppleVoiceprint
from voicewell.session.listener.nvidia import NvidiaDiarizer, NvidiaEncoder, NvidiaLlm, Pass, Size
from voicewell.session.listener.speech_models import Llm, Memory
from voicewell.shared.speech_models import Precision
from voicewell.shared.voiceprints import VoiceprintModel

CPU = torch.device("cpu")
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


def uncaptured(passes: Mapping[Size, Pass]) -> Mapping[Size, Pass]:
    return passes


ON_NVIDIA = partial(NvidiaLlm, precision="half", device=CPU, captures=uncaptured)
ON_NVIDIA_IN_8_BITS = partial(NvidiaLlm, precision="8-bit", device=CPU, captures=uncaptured)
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
                NvidiaEncoder(ctc_folder, precision="half", device=CPU, captures=uncaptured),
                AppleEncoder(ctc_folder, precision=precision),
            )
        )

        assert torch.allclose(on_a_mac, on_nvidia, atol=0.1)

    @pytest.mark.parametrize("seconds", [(0.7, 1.3), (0.7, LONGEST_STRETCH_SECONDS, 1.3)])
    @torch.inference_mode()
    def test_sounds_heard_together_are_heard_as_a_mac_hears_them_one_by_one(
        self, ctc_folder: str, seconds: Sequence[float]
    ) -> None:
        sounds = [*map(a_sound, seconds)]

        together = NvidiaEncoder(ctc_folder, precision="half", device=CPU, captures=uncaptured)(sounds)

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
    def test_a_text_goes_on_after_a_bit_too_long_to_be_captured(self, llm_folder: str) -> None:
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


BANDS, STACKED, WIDTH, SPEAKERS = 16, 8, 128, 8
CLOSE = 0.01


def some_numbers(*shape: int) -> torch.Tensor:
    return torch.randn(shape, generator=torch.Generator().manual_seed(1))


@pytest.fixture
def diarizer_folder(tmp_path: Path) -> str:
    torch.manual_seed(0)
    config = Nemotron3DiarizationConfig(
        audio_config={
            "hidden_size": WIDTH,
            "intermediate_size": 256,
            "num_attention_heads": 2,
            "num_key_value_heads": 2,
            "num_hidden_layers": 2,
            "num_mel_bins": BANDS,
        },
        head_config={"audio_hidden_size": WIDTH, "hidden_size": 32, "num_speakers": SPEAKERS},
    )
    diarizer = Nemotron3DiarizationForAudioFrameClassification(config)
    for weight in diarizer.parameters():
        if weight.dim() > 1:
            torch.nn.init.xavier_normal_(weight)
    torch.nn.init.normal_(diarizer.silence_embeds)
    diarizer.save_pretrained(tmp_path)
    return str(tmp_path)


@pytest.fixture
def voiceprint_file(tmp_path: Path) -> str:
    torch.manual_seed(0)
    weights = dict(convolved("conv1", norm="bn1", channels=(1, 32), size=3))
    before = 32
    for layer, (width, blocks) in enumerate(((32, 3), (64, 4), (128, 6), (256, 3)), start=1):
        for block in range(blocks):
            at = f"layer{layer}.{block}"
            weights |= convolved(f"{at}.conv1", norm=f"{at}.bn1", channels=(before, width), size=3)
            weights |= convolved(f"{at}.conv2", norm=f"{at}.bn2", channels=(width, width), size=3)
            if before != width:
                weights |= convolved(f"{at}.shortcut.0", norm=f"{at}.shortcut.1", channels=(before, width), size=1)
            before = width
    weights |= {"seg_1.weight": torch.randn(256, 5120) / 70, "seg_1.bias": torch.randn(256)}
    weights["projection.weight"] = torch.randn(4, 256)
    torch.save(weights, tmp_path / "avg_model")
    return str(tmp_path / "avg_model")


def convolved(at: str, *, norm: str, channels: tuple[int, int], size: int) -> Mapping[str, torch.Tensor]:
    into, out = channels
    return {
        f"{at}.weight": torch.randn(out, into, size, size) / (into * size * size) ** 0.5,
        f"{norm}.weight": torch.rand(out) + 0.5,
        f"{norm}.bias": torch.randn(out) / 4,
        f"{norm}.running_mean": torch.randn(out) / 4,
        f"{norm}.running_var": torch.rand(out) + 0.5,
    }


class TestAMacTellsVoicesApartAsNvidiaDoes:
    @torch.inference_mode()
    def test_the_diarizer_hears_who_talks(self, diarizer_folder: str) -> None:
        on_nvidia, on_a_mac = NvidiaDiarizer(diarizer_folder, device=CPU), AppleDiarizer(diarizer_folder)
        view = some_numbers(1, 6 * STACKED, BANDS)
        one_remembers_more, ends = some_numbers(2, 20, WIDTH), (20, 13)

        (by_nvidia, by_a_mac) = (each.logits(one_remembers_more, ends=ends) for each in (on_nvidia, on_a_mac))

        assert torch.allclose(on_a_mac.frames(view), on_nvidia.frames(view), atol=CLOSE)
        assert torch.allclose(on_a_mac.silence, on_nvidia.silence, atol=CLOSE)
        assert by_nvidia.shape == (2, 20 * STACKED, SPEAKERS)
        for one, end in enumerate(ends):
            heard = slice(0, end * STACKED)
            assert torch.allclose(by_a_mac[one, heard], by_nvidia[one, heard], atol=CLOSE)

    @torch.inference_mode()
    def test_a_voice_sounds_the_same(self, voiceprint_file: str) -> None:
        speech = some_numbers(16_000) / 10

        on_nvidia = VoiceprintModel(voiceprint_file, device=CPU)(speech)
        on_a_mac = AppleVoiceprint(voiceprint_file)(speech)

        assert on_nvidia.std() > 10 * CLOSE
        assert torch.allclose(on_a_mac, on_nvidia, atol=CLOSE)
