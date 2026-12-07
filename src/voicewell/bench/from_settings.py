"""The Home shelf and the Mac, as the Bench's commands build them from their settings."""

from collections.abc import Mapping

from voicewell.bench.checkout import THIS_CHECKOUT, Checkout
from voicewell.bench.mac import Mac
from voicewell.bench.settings import HomeShelfSettings, MacBenchFolder, TranslatingSettings
from voicewell.bubbles.translator.adapter import HaikuTranslator, OpusTranslator
from voicewell.clock.adapter import SystemClock
from voicewell.hearing.listener.adapter import GpuModels
from voicewell.home_shelf.adapter import TigrisHomeShelf
from voicewell.settings import read_settings


def home_shelf(environment: Mapping[str, str]) -> TigrisHomeShelf:
    """The Home shelf its settings in `environment` name, on the Mac or a GPU a remake rents."""
    return _shelf(read_settings(environment, HomeShelfSettings))


def mac_from_settings(environment: Mapping[str, str]) -> tuple[Mac, Checkout]:
    """This Mac, its Home shelf and Bench folder read from `environment`, and the checkout this code runs from."""
    home, bench_folder = read_settings(environment, HomeShelfSettings, MacBenchFolder)
    mac = Mac.in_folder(_shelf(home), bench_folder.folder, SystemClock())
    return mac, Checkout(THIS_CHECKOUT, lambda candidate: GpuModels.builds_of(candidate.speech_model))


def claude_from_settings(environment: Mapping[str, str]) -> tuple[HaikuTranslator, OpusTranslator]:
    """Claude Haiku, which a translated run translates live with, and Claude Opus, which makes its reference
    translations, with the Anthropic key in `environment`; neither asks anything until used."""
    key = read_settings(environment, TranslatingSettings).anthropic_api_key
    return HaikuTranslator(key), OpusTranslator(key)


def _shelf(home: HomeShelfSettings) -> TigrisHomeShelf:
    return TigrisHomeShelf(home.tigris_home_bucket, home.tigris_home_key_id, home.tigris_home_secret)
