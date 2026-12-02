# 85. One hearing task per session makes every Shared trip, and a hearing failure loses the session

**Status:** Today's approach, open to change by a new ADR (ADR 61). It keeps ADR 36's Shared trips, as ADR 78 left them, and changes only who makes them and what a failure does. It amends ADR 40: besides its fixed set of closes, the Session app drops every Phone connection when its session is lost, with a code that is none of them. The rest of ADR 40 stands.

Whichever Phone's audio completed a beat made the Shared trip for every Phone, inside that Phone's connection. Three things followed (#344):

- If the Listener failed in a trip, only that Phone was dropped, and the session carried on with a Transcript that had quietly stopped being right.
- Trips stayed one after another only because the Listener never paused mid-trip, which nothing promised. A Listener that waited would have let a second connection start a trip over the first.
- The GPU listener's model work ran on the event loop, so while the GPU worked nothing else ran. Arrivals were stamped late and timing checks were answered late, and the Clock match, which drops slow round trips, quietly lost them.

Now the Session app keeps **one hearing task per session**:

- **A Phone's connection only hands in its arrivals and its leaving**, each stamped with the moment it arrives, into the Timeline, which sends the Phone the timing checks the Clock match needs at once.
- **The hearing task makes every Shared trip**, one after another, each time something has been handed in. It runs while any Phone records or is still to be heard. The Listener's promise says trips come one after another, the next once the last is answered, so a Listener may wait during one.
- **The GPU listener's model work runs off the event loop**, in a thread, so arrivals and timing checks keep their true times while the GPU works. Sessions sharing one machine's models still hear one trip at a time, as they did on the event loop, so each trip's measures stay its own. The audio a trip hears never changes while it is heard: the Timeline only adds after what it handed out. The Listener's fake and its Replay answer at once, so session tests and the Bench stay step for step as before.
- **A hearing failure loses the session.** If the hearing task fails, such as when the Listener does, nothing more is heard and the Session app drops every Phone's connections, text and audio, those opened later too. It closes them with 1011, a server's failure, which is no Close of the Phone link's, so the Phone page takes it as a dropped connection and shows its existing session-lost screen: "The connection to the session was lost. Please try again." This is the one thing a person sees change. What happened is written to the App log.

## Considered options

- **A lock around the trip, kept in each connection.** Rejected. It keeps trips one after another, but whichever connection holds the lock still blocks its own arrivals behind the GPU, and a failure still lands on one Phone.
- **The hearing task also takes in the arrivals, from a queue.** Rejected. While a trip ran, arrivals would wait in the queue and their timing checks would go out late, which is the fault this decision removes.
- **A Close of its own for a lost session, with words of its own on the Phone page.** Not taken. The page already shows a dropped connection as the session lost, and the spec (#337) allows no other change a person sees.
- **Dropping only the failing trip and hearing on.** Rejected. The Diarizer's memory of each Phone's speakers would no longer follow from its last window, so the Transcript would go on quietly wrong (ADR 36).

## Consequences

- A GPU failure during a session ends it for every Phone at once, so nobody reads words that have stopped coming.
- Several connections' arrivals may share one trip where each once made its own, so a trip may carry more beats. What is heard doesn't depend on which trip carried a window (ADR 36).
- A trip's App log entry still says how far behind each Phone was as it went; with the GPU off the event loop, that now counts arrivals while the trip ran.
- Starting GPU startup for production (ADR 79) will need to end a lost session's GPU; that is left to its own spec.
