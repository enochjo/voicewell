from pathlib import Path

import pytest

from voicewell.test_front_desk.evening import Voicewell


@pytest.fixture
def v(tmp_path: Path) -> Voicewell:
    return Voicewell(tmp_path)
