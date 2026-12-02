# The Clock match in detail

> **History, not requirements.** This note records what the earlier build did and measured. Nothing here has to be built again. Build the simplest thing the ADRs describe, and add one of these rules only when the Bench or a real session shows what goes wrong without it (`CODING_STANDARDS.md`, Handle only the cases that happen). The note keeps some of the earlier build's words; the glossary's words are the ones to use.

How the Clock match was built and run before this rewrite, and what it learned, so that a rule the new one turns out to need doesn't have to be rediscovered. The reasons are in ADR 120; the measurements behind the main numbers are in `clock-match-on-real-phones.md` and `clock-match-on-test-clips.md`. Every number below is marked **measured**, when a measurement lies behind it, or **unmeasured**, when it was a reasoned first choice. Unmeasured numbers are starting values for the Bench to tune, not findings.

## On the Phone

- The page takes the mic's audio in pieces of **40 ms** (unmeasured), each stamped with the frame count of the browser's own audio clock where it starts. A piece never spans a skip in that count, so a skip reaches the Session app as a gap, not as audio joined across it.
- A run of exact zeros inside sound, of at least **128 frames** (unmeasured), is reported as the mic dropping out, not as silence. Real silence is never exactly zero.
- Every **2 s** (unmeasured) the page sends a mark tying its audio clock to its wall clock: which capture this is (a capture starts every time the mic starts), the audio frame now, and the page's time now.
- The page answers each timing check at once with its own time, so the round trip measures the network rather than the page.
- Each audio piece travels with its number, its capture, its first frame and its rate, then 16-bit samples, on the Phone's own audio connection (ADR 110).

## Timing checks, the rough place

- Timing checks come **5 times 0.2 s apart** when a connection opens, **every 0.2 s** while a new capture's audio is held for a fast one, and **every 5 s** otherwise (all unmeasured).
- Only checks whose round trip took **150 ms or less** count (unmeasured). Of those, only the fastest fifth are used, and never fewer than 3. Each check places the Phone's time at the midpoint of the round trip.
- With less than **60 s** of checks (unmeasured), the Phone's offset is the median of those kept. After that a straight line is fitted through them, so the Phone's clock running fast or slow is followed. The ping clock fits a line to within −9 to +33 ppm (**measured**).
- The doubt in the rough place is half the fastest round trip kept.
- A new capture's audio is held until a fast check arrives. It is released after **2 s and at least 3 checks**, and given up on after **15 s**, holding at most **15 s** of audio (all unmeasured). With no checks at all, audio is placed by when it arrived.
- A capture is placed once, from its first mark plus its frame count. After that its place comes only from counting samples, never from the checks again, so it can't jitter.

## Missing audio

- Every gap is filled with silence on the Recording and logged as Missing audio with its cause: pieces lost, frames skipped, the page resumed, a new capture, or a new page.
- A resume is seen when the page's wall clock runs more than **0.1 s** (unmeasured) ahead of its audio frames between two marks.
- Audio that overlaps what was already written is logged and never written twice.
- A Phone's audio is turned to the session's rate in one place only, with a streaming high-quality resampler, and the stamps are corrected for the resampler's own delay.

## Matching the sound, the exact place

- Matching is GCC-PHAT on **100 to 4000 Hz**, the speech band (**measured**: it left 0.5 to 6 ms of scatter on real Phones).
- A lag counts only when its peak stands at least **8 standard deviations** above the rest of the correlation (unmeasured). In echoing rooms a reflection can still win the peak, so single strays are expected.
- The search covers the rough place's doubt plus **0.25 s** either side (unmeasured). Real Phones needed about ±400 ms, and ±2 s for a badly drifting Android (**measured**), against the ±150 ms the literature suggests.
- While a stretch has no place, a **3 s** window is matched **every 1 s**. Once placed, a **10 s** window **every 10 s** (both **measured**: matching long windows far apart from the start placed none of 67 Test clips; short windows often placed 61 of them, each joining Phone within about 5 s).

## Drift and stretches

- Each stretch fits a straight line through its lags: an offset plus a drift in ppm. Lags more than **20 ms** off the line are dropped, over **3** passes (unmeasured).
- Below **30 s** of matched span (unmeasured), no drift is fitted: the stretch takes the median offset and keeps the last drift it knew. Over less time, ±100 ppm moves the sound by less than the scatter (**measured**).
- A new stretch starts at each new capture, new page and stretch of Missing audio, and when **3 lags in a row** (unmeasured) leave the line, which catches a step in the audio that left no gap (**measured**: such steps left about 10 ms of scatter until matching restarted).
- Drift seen on real Phones: most within 5 to 55 ppm, one Android −551 to −1437 ppm, more than a second within one capture (**measured**).

## The reference

- The reference starts as the Host's Phone's Recording.
- Through Missing audio in the reference, every other Phone carries its last place and drift forward.
- If the reference is silent for **10 s** (unmeasured), the Phone that has sent within the last **2 s**, is placed and was heard most recently becomes the reference, keeping its own place and drift, so the session's clock never jumps.
- Until a Phone is placed, only its latest **60 s** of audio (unmeasured) is kept for hearing; what is let go becomes Missing audio.

## Tried and dropped

- **Timing checks alone.** Off by −83 to +209 ms on real Phones, steady within a capture and different at each new one, and blind to drift (**measured**).
- **The Phone's own figure for its audio rate.** iPhones reported exactly 0 ppm, worked out from the same clock rather than measured; Androids disagreed with the sound by hundreds of ppm (**measured**).
- **The literature's ±150 ms search.** Too narrow for real Phones (**measured**, above).
- **Long windows far apart from the start.** Placed no short Test clip (**measured**, above).
- **Falling back to timing checks, or to the new reference's timing checks, when the reference drops out.** The session's clock would jump by as much as the checks are off.
- **Mixing Phones' audio together, or delay-and-sum.** Needs alignment to about a sample, which drifting Phones never give (ADR 120).
- **Merging the same speech's words across Phones by how alike the text is.** Near and far Phones heard the same speech differently, sometimes in different scripts. Replaced by picking (ADR 120).
- **Choosing Phones before hearing them, or hearing only the loudest few.** Sessions could no longer be replayed (ADR 120).

## Open problems

- A fault in the reference moves every other Phone, and after a handover Phones can be a few milliseconds off for a while.
- A Phone in another room never matches; a Phone that matches late loses the start of what it heard to hearing.
- A Phone joining mid-sentence is placed by the travel time of the one speaker heard after it joined, up to 16 ms off (**measured**).
- With 11 or more Phones on one RTX 5080 machine, the Clock match failed to place some Phones, cause unknown (`phone-ladder.md`).
- A page reload whose audio clock did not restart from zero was once missed as a new page.
