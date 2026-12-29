import importlib
import re
from collections.abc import Mapping
from dataclasses import asdict

from checkout import ROOT
from generated import keep_generated, typescript_file

from voicewell.front_desk.sessions import FIRST_START_SECONDS
from voicewell.front_desk.website.asks import KEY_BYTES, Ask
from voicewell.session.messages import AUDIO_PATH, TEXT_PATH, FromPhone, LanguageChosen, TappedToRecord, ToPhone
from voicewell.shared.languages import LANGUAGES, READABLE
from voicewell.shared.wire import kind_of, typescript

_WIRE = ROOT / "phone_page/page/src/wire"
_RECORDS = re.compile(r"^const records: Records = (\{.*?^\});", re.MULTILINE | re.DOTALL)
_ASKS: Mapping[str, str] = {
    "readonly sign_in: string": "readonly sign_in: SignInMark",
    "readonly key: string": "readonly key: PageKey",
}
_MESSAGES: Mapping[str, str] = {
    "readonly audio_key: string": "readonly audio_key: AudioKey",
    "readonly language: string": "readonly language: Language",
    "readonly key: string": 'readonly key: Named<string, "HostKey" | "GuestKey">',
}
_ASKED_WITH = """export type SignInMark = Named<string, "SignInMark">;

export type PageKey = HostKey | GuestKey;

"""
_SAID_WITH = """export type AudioKey = Named<string, "AudioKey">;

export type Language = Named<string, "Language">;

"""


def _checked(written: str, named: Mapping[str, str], *, with_names: str) -> str:
    for plain, name in named.items():
        written = written.replace(plain, name)
    return _RECORDS.sub(
        lambda found: f"{with_names}export const records = {found[1]} as const satisfies Records;", written
    )


if __name__ == "__main__":
    asked = {
        kind_of(ask.asked): asdict(ask)
        for ask in vars(importlib.import_module(Ask.__module__)).values()
        if isinstance(ask, Ask)
    }
    session = {
        "TEXT_PATH": TEXT_PATH,
        "AUDIO_PATH": AUDIO_PATH,
        "toPhone": ToPhone,
        "languageChosen": LanguageChosen,
        "targetLanguages": {code: LANGUAGES[code].own_name for code in READABLE},
        "targetLanguageDeviceTags": {code: LANGUAGES[code].device_tag for code in READABLE},
    }
    keep_generated(
        {
            _WIRE / "front_desk_asks.ts": typescript_file(
                _checked(
                    typescript({"asks": asked, "KEY_BYTES": KEY_BYTES, "FIRST_START_SECONDS": FIRST_START_SECONDS}, []),
                    _ASKS,
                    with_names=_ASKED_WITH,
                ),
                module="voicewell.front_desk",
            ),
            _WIRE / "session_messages.ts": typescript_file(
                _checked(typescript(session, [FromPhone, TappedToRecord]), _MESSAGES, with_names=_SAID_WITH),
                module="voicewell.session.messages",
            ),
        }
    )
