# 90. A Phone is known by its Recording's name, and a beat is one value the Timeline owns

**Status:** Today's approach, open to change by a new ADR (ADR 61). It changes the Listener port that ADR 84 kept as it was, and the Recorded hearing's format; the rest of ADR 84 stands.

Hearing numbered each Phone in the order Phones tapped to record, and a Listener that heard Phones by name, the Listener's fake and its Replay, was handed a callback to turn that number back into the Phone's name, threaded through playing a table. A Recorded hearing kept its beats by that number, so a replay silently depended on the Phones tapping in the same order as when it was made (#355).

**A Phone is known by its Recording's name**, from the Phone link through Hearing, the Timeline, the Listener port and the Transcript to the words it hands back. A Stand-in Phone names its Simulated Phone on the path of its audio connection, as the Phone link offers; a Phone page names none, and the Phone link makes a name for its Recording. The Phone link refuses an audio connection that names its Recording as an earlier one was named, so every Recording in a session has a name of its own. The Phones in a Shared trip still come in the order they tapped, so what the Transcript chooses is unchanged. The Listener's fake and the Replay read a window's Phone by its name, and a Recorded hearing keeps its beats by it. The Recorded hearing's format is raised, so every hearing kept before goes stale by the way it was heard, and is remade on the next Bench run, as any stale hearing is (ADRs 46, 68).

**A beat is one value, owned by the Timeline:** its place on the Hearing grid, counted from 1, from which alone it gives when it falls and its middle stretch. Beats stay keyed by their place (#327). What Hearing hands the Transcript at a beat carries that value, not copies of its times.

## Considered options

- **Carry the Phone's name on the Window beside Hearing's number.** Rejected. The Transcript's words would still be numbered, so playing a table would still need a callback, from the Stand-in Phones, to name them.
- **Name every Phone by its audio connection's key.** Rejected. A Phone page whose recorder fails taps again on the same key, so two Recordings would share a name, and the Stand-in Phones could not choose the names their scripts use.
- **Have the Phone page send a name with its tap to record.** Rejected. It changes a message both halves of the Phone link read, for a name only Stand-in Phones need.

## Consequences

- Every Recorded hearing kept today goes stale; none is remade until the owner runs the Bench again.
- A Phone page's Recording has a made-up name in the App log's Shared trip entries, where its number was.
