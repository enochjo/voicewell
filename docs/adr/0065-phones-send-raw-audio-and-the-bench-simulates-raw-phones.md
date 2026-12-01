# 65. Phones send raw audio, and the Bench simulates raw Phones

**Status:** Today's approach, open to change by a new ADR (ADR 61).

The Phone recorder asks the browser to switch off its own clean-up: automatic volume levelling, noise removal and echo removal, which phone browsers otherwise switch on. Each Phone sends what its mic hears. The Bench's simulated Phones are raw to match, each with only its own mic sensitivity and hiss (ADR 64).

We chose this because the clean-up changes each Phone's audio by itself, differently from Phone to Phone and from moment to moment. That works against three things that compare Phones. The Clock match lines Phones up by their shared sound (ADR 32). Choosing which Phone transcribes a person judges how far speech rises above each Phone's Background noise level (ADR 78). Each turn is credited to a voice by how it sounds (ADR 77). The Bench and the Phones must hear alike, or the Bench tunes the app for audio no session sends.

## Considered options

- **Leaving the browser's clean-up on, and simulating it on the Bench.** Rejected. Each phone maker's clean-up is its own and can't be copied faithfully, and it would still muddy the comparisons above.
- **Leaving it on in Phones while the Bench stays raw.** Rejected. The Bench would score audio unlike any session's.

## Consequences

- A Phone's audio carries more room noise and echo than people expect from a phone call. The app, not the Phone, is responsible for coping with it.
- Some browsers may not honour the request on every device. Whether that happens is worked out once a session shows it.
