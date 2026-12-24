"""Telling which language a Bubble's words are in, by the scripts they are written in and, of languages sharing one, by a
model that reads them."""

import itertools
from functools import cache
from typing import Any

import regex

from voicewell.shared.languages import LANGUAGES

__all__ = ["LanguageTeller"]


# GlotLID v4's pinned build, Apache 2.0 plus notices, run on the processor; the full model, not the small one, far less
# accurate on short text (measured).
_GLOTLID = "cis-lmu/glotlid"
_GLOTLID_REVISION = "239893c93463dda1119e118891efe60ccf0062bf"
_GLOTLID_FILE = "model_v4.bin"


class LanguageTeller:
    """Tells which language words are in, for a session that may hear those of `may_hear`. Making it takes seconds if any two
    share a script, as the model that reads them loads, so it is made before any Phone is here to wait; telling never does."""

    def __init__(self, may_hear: frozenset[str], sure: float) -> None:
        self._sure = sure
        share_a_script = any(
            set(LANGUAGES[one].scripts) & set(LANGUAGES[other].scripts)
            for one, other in itertools.combinations(may_hear, 2)
        )
        self._glotlid = _glotlid() if share_a_script else None

    def language_of(self, text: str, source_languages: frozenset[str], last: str | None) -> str | None:
        """Which of `source_languages` the heard words `text` are in, or None for another; of those tied on a script, the one
        read as holding `sure` of the tied likelihood, else `last`, their voice's last language, if tied, else first."""
        # Runs, not letters, are counted, so two borrowed words don't outvote the language around them.
        runs = {code: len(_own_script_runs(code).findall(text)) for code in source_languages}
        if any(runs.values()):
            most = max(runs.values())
            tied = [code for code in LANGUAGES if runs.get(code) == most]
            # English words are dropped into every language, and hardly ever the other way round: GlotLID too read 14 of 18
            # short texts tied between English and Korean or Khmer as the latter.
            tied = [code for code in tied if LANGUAGES[code].scripts != ("Latn",)] or tied
            if len(tied) > 1 and (told := self._told_apart(text, tied)) is not None:
                return told
        elif regex.search(r"\p{L}", text) or not source_languages:
            return None
        else:
            tied = [code for code in LANGUAGES if code in source_languages]
        return last if last in tied else tied[0]

    def _told_apart(self, text: str, tied: list[str]) -> str | None:
        """Which of `tied` GlotLID reads `text` as, measured among them alone, or None when its choice holds less than `sure`
        of their likelihood, or it isn't here, as no two languages this session may hear share a script."""
        if self._glotlid is None:
            return None
        labels, likelihoods = self._glotlid.predict(" ".join(text.split()), k=-1)
        read = dict(zip(labels, likelihoods, strict=True))
        among = {code: float(read.get(f"__label__{LANGUAGES[code].glotlid_label or code}", 0.0)) for code in tied}
        best = max(among, key=among.__getitem__)
        total = sum(among.values())
        return best if total > 0 and among[best] / total >= self._sure else None


@cache
def _glotlid() -> Any:
    """The language-telling model, 0.78 GB, loaded once a program."""
    import fasttext
    from huggingface_hub import hf_hub_download

    return fasttext.load_model(hf_hub_download(_GLOTLID, _GLOTLID_FILE, revision=_GLOTLID_REVISION))


@cache
def _own_script_runs(code: str) -> regex.Pattern[str]:
    """Finds each run of letters in the scripts the language of `code` writes its own words in, marks on them included."""
    own = "".join(rf"\p{{sc={script}}}" for script in LANGUAGES[code].scripts)
    return regex.compile(rf"[{own}][{own}\p{{M}}]*")
