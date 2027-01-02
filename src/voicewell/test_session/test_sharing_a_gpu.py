import asyncio
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import torch
from transformers import Nemotron3DiarizationConfig, Nemotron3DiarizationForAudioFrameClassification

from voicewell.session.listener.apple import AppleDiarizer, AppleVoiceprint
from voicewell.session.listener.gpu import Turns
from voicewell.session.listener.nvidia import NvidiaDiarizer
from voicewell.shared.tasks import first_done
from voicewell.shared.voiceprints import VoiceprintModel

NO_CARD = torch.device("cpu")
BANDS, STACKED, WIDTH, SPEAKERS = 16, 8, 128, 8
CLOSE = 0.01
A_CHANCE_SECONDS = 0.2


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
        on_nvidia, on_a_mac = NvidiaDiarizer(diarizer_folder, device=NO_CARD), AppleDiarizer(diarizer_folder)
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

        on_nvidia = VoiceprintModel(voiceprint_file, device=NO_CARD)(speech)
        on_a_mac = AppleVoiceprint(voiceprint_file)(speech)

        assert on_nvidia.std() > 10 * CLOSE
        assert torch.allclose(on_a_mac, on_nvidia, atol=CLOSE)


class TestTakingTurnsOnOneGpu:
    def test_what_was_said_is_finished_before_live_words_go_on(self) -> None:
        assert asyncio.run(order_of_work(Turns(ThreadPoolExecutor(max_workers=1)))) == ["said", "said", "live"]

    def test_live_words_wait_for_nobody_on_a_gpu_that_does_several_things_at_once(self) -> None:
        assert asyncio.run(order_of_work(Turns(None))) == ["said", "live", "said"]


async def order_of_work(turns: Turns) -> list[str]:
    done, one_part_is_said, live_had_its_chance = list[str](), asyncio.Event(), asyncio.Event()

    async def finishes_what_was_said() -> None:
        with turns.unfinished.one_more():
            await turns.does(done.append, "said")
            one_part_is_said.set()
            await first_done(live_had_its_chance.wait(), asyncio.sleep(A_CHANCE_SECONDS))
            await turns.does(done.append, "said")

    async def writes_live_words() -> None:
        await one_part_is_said.wait()
        await turns.lets_others_finish()
        await turns.does(done.append, "live")
        live_had_its_chance.set()

    await asyncio.gather(finishes_what_was_said(), writes_live_words())
    return done
