from generated import ROOT, keep_generated, typescript_file

from voicewell.front_desk.website.asks import ASKS, KEY_BYTES
from voicewell.session.phones.messages import (
    AUDIO_PATH,
    TEXT_PATH,
    FromPhone,
    FromRecorder,
    ToPhone,
    ToRecorder,
)
from voicewell.shared.languages import LANGUAGES, READABLE
from voicewell.shared.wire import kind_of, typescript

WORLD = ROOT / "phone_page/page/src/world"

if __name__ == "__main__":
    asks = {kind_of(ask.asked): {"path": ask.path, "asked": ask.asked, "answers": ask.answers} for ask in ASKS}
    session = {
        "textPath": TEXT_PATH,
        "audioPath": AUDIO_PATH,
        "toPhone": ToPhone,
        "toRecorder": ToRecorder,
        "targetLanguages": {code: LANGUAGES[code].own_name for code in READABLE},
        "targetLanguageDeviceTags": {code: LANGUAGES[code].device_tag for code in READABLE},
    }
    keep_generated(
        {
            WORLD / "front_desk_asks.ts": typescript_file(
                typescript({"asks": asks, "keyBytes": KEY_BYTES}), module="voicewell.front_desk.website.asks"
            ),
            WORLD / "session_messages.ts": typescript_file(
                typescript(session, [FromPhone, FromRecorder]), module="voicewell.session.phones.messages"
            ),
        }
    )
