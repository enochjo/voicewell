# 60. Voicewell is for mixed-language groups in one room, judged by the right words, then speed, then cost

**Status:** Replaced by ADR 76, which judges Voicewell by the right words from the right person within limits on delay, steadiness and cost.

Voicewell is for small groups who meet in one room, such as a church ministry, where not everyone shares a language. Everyone puts their Phone on the table, and each person follows what is said, and who said it, in the language they choose.

When two quality goals pull against each other, the higher one wins:

1. **The right words, from the right person.** What a reader sees is what was said, credited to whoever said it.
2. **Speed.** Words reach readers soon after they are spoken.
3. **Cost.** A session costs the Host as little as possible per hour. Hosts pay RunPod's price plus 10% (ADR 49), so any saving reaches them directly.

Whatever way of hearing the app uses must let the Bench replay what the models heard (Recorded hearings), so trying a setting costs seconds, not a GPU rental (ADRs 22, 23).

## Targets

Each target is a direction. Whether it is met is recorded only in the research note named beside it, never copied here, so this ADR doesn't change when a measurement does.

- **Words start showing within 1 second of being spoken** (`docs/research/phone-ladder.md`). A word is final only about half a window after it is said (ADR 13), and a Saved line shows later still, so final words don't meet it. Bringing them closer without costing the first goal is open.
- **A finished, translated Bubble soon after the speaker pauses.** No number yet.
- **At least 10 Phones in one session on one GPU, and more is better** (`docs/research/phone-ladder.md`). How many a Card keeps up with varies several-fold between Cards.
- **Every language the speech model knows.** Assumed, not measured. The Bench scores English only, because no open, transcribed Korean meeting recording has been found (ADR 22); other languages are trusted to the Omnilingual model (ADR 37). A source of such recordings would be worth adding to the Bench.

We chose this ordering because a reader who sees wrong words, or words credited to the wrong person, is worse off than one who waits a moment, and a session nobody can follow is too expensive at any price.
