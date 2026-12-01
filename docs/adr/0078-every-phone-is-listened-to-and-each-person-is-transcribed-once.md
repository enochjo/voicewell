# 78. Every Phone is listened to, and each person is transcribed once

**Status:** Fixed by the owner: every Phone is always listened to. The rest is today's approach, open to change by a new ADR (ADR 61). It replaces ADRs 17 and 36.

At each beat of the Hearing grid, every placed Phone is **listened to**: the Diarizer and the voiceprint model hear the audio each Phone owes them, so who is talking where is known for every Phone (ADR 77). But the speech model **transcribes** only the Phones chosen for that beat, so each person is sent to it once.

The choice is made just before the beat is heard, with no speech model involved, from two things: the turns heard up to the last beat, and this beat's loudness on every Phone. Each Temporary voice those turns sound like and have talking at the beat is given the Phone where such a turn rises furthest above that Phone's Background noise level. Then one more Phone, the one of the rest whose sound over the beat rises furthest above its Background noise level, is transcribed for anyone starting to talk, since their turn isn't heard yet. Only those Phones are transcribed. Each voice's words at a beat are kept from one Phone only: the one chosen for it, or, for a voice nobody chose for, the first transcribed Phone that heard it. Saved lines are cut per Temporary voice, not per Phone, so one person handed from one Phone to another stays one line.

Listening and transcribing travel together in one **Shared trip** per beat, carrying every Phone's audio owed to the Diarizer and voiceprint model and the chosen Phones' Grid runs. The rest of ADR 36's Shared trips stands: a trip waits for a lagging Phone only as long as a setting allows, carries every beat that is ready, and never pads a short window, so what is heard doesn't depend on which trip carried it. A Phone heard late, as after a stall, is chosen for at its own beats on what is known then, and never keeps the words of a voice another Phone already kept at that beat.

**Recorded hearings** still keep every Phone's speech-model guesses, as the Bench records them with every window transcribed. So any way of choosing replays on the Mac without renting a GPU (ADR 23), and the hearings recorded before this change still replay.

Picking, which transcribed every Phone and dropped each word some other Phone heard better, and Overheard handling are deleted.

## Considered options

- **Transcribing every Phone and picking afterwards**, ADRs 17 and 36 until now. Replaced: the speech model's work grew with every Phone on the table rather than with the people talking, and dropping copies afterwards left many in: 63 of every 92 extra words per 100 on the Test clips were Overheard copies (#107).
- **Choosing from this beat's turns**, listening first and transcribing in a second trip. Not taken: two trips a beat add a trip's cost and delay to every word. The Diarizer gives turns about a second behind the sound, so last beat's turns barely reach this beat's middle stretch; the Phone for anyone starting to talk covers that gap.
- **Transcribing every Phone loud above its Background noise level.** Not taken: at a table every Phone hears whoever talks, so it would transcribe nearly every Phone and bring the copies back.

## Consequences

- Someone who starts talking is heard, for their first second or two, from the one Phone loudest above its Background noise level then. When two people start at once by different Phones, only one of them is transcribed until their turns are heard. Transcribing two Phones on close calls comes with a later ticket of spec #240.
- Each beat transcribes one Phone for each voice talking on a Phone of its own, plus one, so GPU work follows the people talking, not the Phones on the table.
- A Recorded hearing's GPU time is measured with every Phone transcribed, so the Bench's cost per hour still counts every Phone transcribed until hearings record listening and transcribing apart.
- A turn is still credited to a Temporary voice, and pooled into its voiceprint, only once a word is heard in it (ADR 77). A Phone not transcribed has no words, so its turns are only compared with the voices, never pooled into them. Pooling every turn as it is heard was tried while building this and lost badly: the turns without words, often short or faint, blurred the voices.
