# 46. Recorded hearings go stale by the places and beats a session asks, never by code

**Status:** Today's approach, open to change by a new ADR (ADR 61).

A Recorded hearing keeps, for each Phone, the beats the session asked of the models and where the Clock match placed each beat in the Phone's audio. A replay compares what the session asks now with what was kept. It refuses when a Phone is asked another beat, a beat lands somewhere else, or a beat kept is never asked, and the refusal names the Test clip and the Phone. Places that differ by a few samples still replay, because a GPU and the Mac can round the Clock match a sample or two apart. A Recorded hearing still goes stale when the Test clip's audio, a model build, the window or Times heard change. Nothing about the code of the Clock match, or of the step that turns its places into beats, is recorded.

The Bench finds stale Recorded hearings by replaying them on the Mac first, which costs nothing, and rents a GPU only for the Test clips the Mac refused. When the hearings brought home from that rental still won't replay on the Mac, the Bench stops and names each Test clip and Phone, rather than ending as if the rental had worked.

We chose this because a fingerprint of the code made every edit stale, even a refactor or a Python upgrade that moves no place. Each one meant a paid rental to remake hearings that would have come out the same. Checking the places and beats themselves catches every change the models would hear and none they wouldn't.

## Considered options

- **A fingerprint of the Clock match's code and its settings.** Replaced. A change that moved nothing still remade every Recorded hearing on a rental.
- **Places compared exactly.** Rejected. Recorded hearings are made on a GPU and replayed on the Mac, and the two can round the Clock match's correlation a sample or two apart, so every hearing would refuse on the Mac.
- **Running the Clock match again before each replay to see if anything moved.** Rejected. The replay already runs the whole session, and the session asks the places as it goes, so a second pass adds time and finds nothing more.
