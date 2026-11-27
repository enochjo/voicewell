# 8. Every Phone records, on an audio connection of its own

**Status:** Fixed by the owner: every Phone records. The rest is today's approach, open to change by a new ADR (ADR 61).

Every Phone in a session records, the Host's Phone and each Guest's Phone alike, up to the session's Recording limit. The limit is counted when a person taps to record. Past it, the tap is answered that the session's recording places are full, and the Phone goes on showing the session as any Phone does before its tap. It is not another kind of Phone, and when a place frees, the next tap takes it. The limit is a setting, an unmeasured starting value to be set from how many Phones a Card keeps up with (`docs/research/phone-ladder.md`). Each sends its audio on a connection separate from its text, so audio and text fail and reconnect separately. Each Phone has one Recording per session, carried on across reconnects.

## Consequences

- Recording in a browser needs every Phone in the foreground with its screen on. iPhone Safari mutes the microphone when the page is hidden or the screen locks, and a call on Android leaves the page silent with no error, so stretches of Missing audio are expected, and each is logged. What caused one is worked out only once a diagnosis has needed it.
