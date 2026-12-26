import sys
from collections.abc import Mapping

from huggingface_hub.errors import (
    HfHubHTTPError,
    LocalEntryNotFoundError,
    RemoteEntryNotFoundError,
    RepositoryNotFoundError,
    RevisionNotFoundError,
)

from voicewell.session import as_shipped
from voicewell.session.bubbles.telling_language import LanguageTeller, glotlid_label, load_glotlid, share_a_script
from voicewell.shared.languages import LANGUAGES

_SAID_IN: Mapping[str, str] = {"我们 明天 开会": "zho_Hans", "会議室": "jpn_Jpan"}


def _found_wrong() -> list[str]:
    known = load_glotlid().likelihoods("a")
    sharing = [
        code
        for code in LANGUAGES
        if any(share_a_script(frozenset({code, other})) for other in LANGUAGES if other != code)
    ]
    unknown = [f"the model has no label {glotlid_label(code)}" for code in sharing if glotlid_label(code) not in known]
    return [*unknown, *_mistaken()]


def _mistaken() -> list[str]:
    either = frozenset(_SAID_IN.values())
    teller = LanguageTeller(either, as_shipped().config.translation.shared_script_sureness, load_glotlid)
    mistaken = []
    for text, spoken in _SAID_IN.items():
        (other,) = either - {spoken}
        if (heard := teller.language_of(text, either, last=other)) != spoken:
            mistaken.append(f"the model takes {text}, which is {spoken}, for {heard}")
    return mistaken


if __name__ == "__main__":
    asked_for_by_name = bool(sys.argv[1])
    if not asked_for_by_name and not share_a_script(as_shipped().may_hear):
        print("No shipped session hears languages that share a script. To try it anyway: scripts/check language-model")
        sys.exit(3)
    try:
        found = _found_wrong()
    except (RepositoryNotFoundError, RevisionNotFoundError, RemoteEntryNotFoundError) as gone:
        found = [f"Hugging Face no longer has the pinned model: {gone}"]
    except (HfHubHTTPError, LocalEntryNotFoundError) as unreached:
        print(f"The model couldn't be fetched: {unreached}")
        sys.exit(2)
    print("\n".join(found))
    sys.exit(1 if found else 0)
