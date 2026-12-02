# Clock match on real Phones

Measurements behind ADR 120, from issues #169 and #176 (November 2026). The full notes were deleted with the other research notes and are in git history: `docs/research/lining-up-phone-recordings.md` and `docs/research/lining-up-real-recordings.md`, before commit 3db2199. Issues #212, #281 and #283 followed up.

## What the literature says (#169)

- Systems that line up unsynchronised consumer devices (CHiME-5 and 6, Microsoft's seven-device meetings, LibriWASN) all get the fine offset from the audio itself, by cross-correlation (GCC), re-estimated every 10 to 30 s, plus an estimate of each device's audio rate drift.
- Recent Android phones drift within about ±20 ppm against a reference; ±100 ppm is the usual planning figure. No published figure covers recent iPhones or audio captured through a browser.
- Timing from pings (NTP-style, keeping the fastest round trips) is good to a few tens of milliseconds on Wi-Fi: enough to narrow the search, not to give a sample-exact place.

## What real Phones did (#176)

Two real sessions with three or more Phones, lined up offline by GCC-PHAT on 100 to 4000 Hz, 4 s windows every 10 s, against the Host's Phone.

- **Placement from pings was off by −83 to +209 ms** within long stretches, steady inside a stretch and changing at every new capture or stretch of Missing audio. In one session every Guest's Phone sat 97 to 209 ms late.
- **One Android drifted about −551 to −1437 ppm**, more than a second off within one capture. Every iPhone, and the other Android, drifted 5 to 55 ppm on clean stretches.
- **Matching the sound left 0.5 to 6 ms of scatter** around a straight line on clean stretches. Stretches holding a step that left no Missing audio left about 10 ms, so matching must also restart where consecutive lags jump.
- **The Phones' own audio rate figures could not be trusted.** On iPhones they read exactly 0 ppm, worked out from the same clock rather than measured; on Androids they disagreed with the sound by hundreds of ppm.
- The ping clock itself fitted a straight line to within −9 to +33 ppm, with 1 to 8 ms scatter, except on one slow link.
- As placed by pings, a sound search needed about ±400 ms for most Recordings and ±2 s for the drifting Android, not the ±150 ms the literature suggested.

## Conclusion

Pings give a rough place and narrow the search; matching the sound gives the exact place and is the only way to see drift.
