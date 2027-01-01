from collections.abc import Sequence
from dataclasses import asdict, fields

from checkout import ROOT
from generated import keep_generated, typescript_file
from typing_extensions import TypeForm

from voicewell.front_desk.sessions import FIRST_START_SECONDS
from voicewell.front_desk.website.asks import ASKS, BUY_PATH, Buy
from voicewell.hosting.page_asks import HOST_LINK_MARK, KEY_BYTES
from voicewell.session.messages import AUDIO_PATH, TEXT_PATH, FromPhone, TappedToRecord, ToPhone
from voicewell.shared.desk_link import GuestKey, HostKey, SessionKey
from voicewell.shared.languages import LANGUAGES, READABLE
from voicewell.shared.wire import kind_of, typescript

_WIRE = ROOT / "phone_page/page/src/wire"
_KEYS: Sequence[TypeForm[object]] = (HostKey, GuestKey, SessionKey)

if __name__ == "__main__":
    asks = {kind_of(ask.asked): asdict(ask) for ask in ASKS}
    session = {
        "TEXT_PATH": TEXT_PATH,
        "AUDIO_PATH": AUDIO_PATH,
        "toPhone": ToPhone,
        "targetLanguages": {code: LANGUAGES[code].own_name for code in LANGUAGES},
        "readableLanguageDeviceTags": {code: LANGUAGES[code].device_tag for code in READABLE},
    }
    keep_generated(
        {
            _WIRE / "keys.ts": typescript_file(
                typescript({}, _KEYS, printed_in={}), module="voicewell.shared.desk_link"
            ),
            _WIRE / "front_desk_asks.ts": typescript_file(
                typescript(
                    {
                        "asks": asks,
                        "BUY_FORM": {"path": BUY_PATH} | {field.name: field.name for field in fields(Buy)},
                        "KEY_BYTES": KEY_BYTES,
                        "HOST_LINK_MARK": HOST_LINK_MARK,
                        "FIRST_START_SECONDS": FIRST_START_SECONDS,
                    },
                    [],
                    printed_in={"keys": _KEYS},
                ),
                module="voicewell.front_desk",
            ),
            _WIRE / "session_messages.ts": typescript_file(
                typescript(session, [FromPhone, TappedToRecord], printed_in={"keys": _KEYS}),
                module="voicewell.session.messages",
            ),
        }
    )
