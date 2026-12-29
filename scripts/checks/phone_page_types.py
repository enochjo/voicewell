import importlib
from dataclasses import asdict

from checkout import ROOT
from generated import keep_generated, typescript_file

from voicewell.front_desk.sessions import FIRST_START_SECONDS
from voicewell.front_desk.website.asks import KEY_BYTES, Ask
from voicewell.session.messages import AUDIO_PATH, TEXT_PATH, FromPhone, LanguageChosen, TappedToRecord, ToPhone
from voicewell.shared.desk_link import PageKey
from voicewell.shared.languages import LANGUAGES, READABLE
from voicewell.shared.wire import kind_of, typescript

_WIRE = ROOT / "phone_page/page/src/wire"
_LANGUAGE = 'export type Language = Named<string, "Language">;\n\n'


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
                typescript(
                    {"asks": asked, "KEY_BYTES": KEY_BYTES, "FIRST_START_SECONDS": FIRST_START_SECONDS}, [], told_in={}
                ),
                module="voicewell.front_desk",
            ),
            _WIRE / "session_messages.ts": typescript_file(
                typescript(session, [FromPhone, TappedToRecord], told_in={"./front_desk_asks": [PageKey]})
                .replace("readonly language: string", "readonly language: Language")
                .replace("export const records", _LANGUAGE + "export const records"),
                module="voicewell.session.messages",
            ),
        }
    )
