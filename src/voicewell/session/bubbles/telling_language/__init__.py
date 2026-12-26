import itertools
from collections.abc import Callable, Mapping, Sequence
from functools import cache
from typing import Protocol

import regex

from voicewell.shared.languages import GLOTLID_LABELS, LANGUAGES

__all__ = ["GLOTLID", "GlotLid", "LanguageTeller", "glotlid_label", "load_glotlid", "share_a_script"]


GLOTLID = "cis-lmu/glotlid"
_GLOTLID_REVISION = "239893c93463dda1119e118891efe60ccf0062bf"
_GLOTLID_FILE = "model_v4.bin"
_EVERY_LABEL = -1


class GlotLid(Protocol):
    def likelihoods(self, text: str, /) -> Mapping[str, float]: ...


class LanguageTeller:
    def __init__(self, may_hear: frozenset[str], sure: float, load_glotlid: Callable[[], GlotLid]) -> None:
        self._sure = sure
        self._glotlid = load_glotlid() if share_a_script(may_hear) else None

    def language_of(self, text: str, source_languages: frozenset[str], *, last: str | None) -> str | None:
        runs = {code: len(_own_script_runs(code).findall(text)) for code in source_languages}
        if any(runs.values()):
            most = max(runs.values())
            tied = [code for code in LANGUAGES if runs.get(code) == most]
            tied = [code for code in tied if LANGUAGES[code].scripts != ("Latn",)] or tied
            if len(tied) > 1 and (told := self._told_apart(text, tied)) is not None:
                return told
        elif regex.search(r"\p{L}", text) or not source_languages:
            return None
        else:
            tied = [code for code in LANGUAGES if code in source_languages]
        return last if last in tied else tied[0]

    def _told_apart(self, text: str, tied: Sequence[str]) -> str | None:
        if self._glotlid is None:
            return None
        likelihoods = self._glotlid.likelihoods(" ".join(text.split()))
        among = {code: likelihoods.get(glotlid_label(code), 0.0) for code in tied}
        best = max(among, key=among.__getitem__)
        total = sum(among.values())
        return best if total > 0 and among[best] / total >= self._sure else None


def glotlid_label(code: str) -> str:
    return f"__label__{GLOTLID_LABELS.get(code, code)}"


def share_a_script(codes: frozenset[str]) -> bool:
    scripts = [set(LANGUAGES[code].scripts) for code in codes]
    return any(one & other for one, other in itertools.combinations(scripts, 2))


@cache
def load_glotlid() -> GlotLid:
    import fasttext
    from huggingface_hub import hf_hub_download

    model = fasttext.load_model(hf_hub_download(GLOTLID, _GLOTLID_FILE, revision=_GLOTLID_REVISION))
    return _FastTextGlotLid(model.predict)


class _FastTextGlotLid:
    def __init__(self, predict: Callable[[str, int], tuple[Sequence[str], Sequence[float]]]) -> None:
        self._predict = predict

    def likelihoods(self, text: str, /) -> Mapping[str, float]:
        labels, likelihoods = self._predict(text, _EVERY_LABEL)
        return {label: float(likelihood) for label, likelihood in zip(labels, likelihoods, strict=True)}


@cache
def _own_script_runs(code: str) -> regex.Pattern[str]:
    own = "".join(rf"\p{{sc={script}}}" for script in LANGUAGES[code].scripts)
    return regex.compile(rf"[{own}][{own}\p{{M}}]*")
