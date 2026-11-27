# Clock match on the Bench's Test clips

Measured for issue #795 (November 2026) on Test clip set 18e74d09, the first set whose Phones carry made-up offsets and drift. Every second Phone was given an offset between −80 and +210 ms (the span the timing checks were off by on real Phones, `clock-match-on-real-phones.md`) and a drift between −100 and +100 ppm (the usual planning figure). The 67 two-Phone Test clips, including those where the second Phone joins mid-sentence, were played through the Bench's playing with the models stood in, and the Clock match's last place for the second Phone was compared with its made-up offset plus the difference in how far the sound travels to each Phone, averaged over the speakers.

## At the pace it matched live Phones before #804

Matching a 10 s window every 10 s from the start, the Clock match settled on no place in any of the 67 Test clips. They last 4 to 21 s, and it needs three matched windows before it gives a place. On the Bench, each second Phone therefore stays where its timing checks put it, off by its whole made-up offset.

## Matched more often

Matching a 3 s window every second, it settled in 61 of the 67. Five it didn't settle in were Background sound clips under 6 s long, and one was a Phone joining mid-sentence.

- Its place was within −11 to +11 ms of the expected place, with a median of +0.2 ms. The widest misses were in Test clips with two speakers, where the place followed one speaker's travel rather than the average.
- The scatter around its line was 0 to 8 ms, about what it left on real Phones.
- It saw no drift in any of them. It doesn't fit a drift until it has matched over 30 s, and ±100 ppm over 21 s moves the sound by at most 2 ms, less than the scatter.

## At live settings, settling fast (#804)

Since #804 the Clock match matches a 3 s window every second while a stretch has no place, and a 10 s window every 10 s once placed, live and on the Bench alike. Played the same way, on the same set, it settled in 61 of the 67, the same six missing as above.

- Its place was within −8 to +16 ms of the expected place, median +0.5 ms. Every miss past ±10 ms was a Phone joining mid-sentence, where only the speaker talking after the join is heard by both, so the place follows that speaker's travel rather than the average over the speakers.
- The scatter around its line was 0 to 8 ms.
- A joining Phone was first placed 5 s after it joined, in every Test clip it was placed in.
- On a made-up 300 s two-Phone session with a 70 ms offset and 60 ppm drift, the settled place, drift and scatter matched the old pace's: 70.9 ms, 60.0 ppm, 0.2 ms.

## Conclusion

The made-up offsets reach the Clock match as live Phones' errors do, and it finds them within its usual scatter when it matches often enough. Matching short windows often until a Phone is placed settles it within seconds of shared sound, short enough for the Test clips at live settings, and leaves the settled place as steady as before.
