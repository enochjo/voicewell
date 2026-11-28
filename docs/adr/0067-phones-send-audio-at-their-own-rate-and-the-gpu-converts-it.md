# 67. Phones send audio at their own rate, and the GPU converts it

**Status:** Today's approach, open to change by a new ADR (ADR 61).

Each Phone sends what its mic records, at the rate the phone records it, usually 48 kHz and on some phones 44.1 kHz. The Phone page does no conversion. The GPU converts every Phone's audio to the models' 16 kHz in one place, the step whose timing correction the Clock match relies on (ADR 32).

The Bench's simulated Phones send 48 kHz to match, so every Bench run also runs that conversion. Test clips are kept on the Home shelf as the finished audio each simulated Phone sends, 48 kHz, losslessly compressed (FLAC), so every machine hears exactly the same samples.

We chose this because it keeps the codebase simplest overall. There is one converter, written once, beside the Clock match that depends on it, and the Bench tests it end to end. The Phone page stays a recorder that sends what it hears, in the same spirit as ADR 65's raw audio.

## Considered options

- **The Phone page asks the browser for 16 kHz.** Rejected. Phone browsers don't reliably honour the request. iPhone Safari has been reported delivering about 12,000 samples a second when asked for 16,000 ([WebKit bug 251350](https://bugs.webkit.org/show_bug.cgi?id=251350)), and 16 kHz has misbehaved with AirPods ([WebKit bug 216349](https://bugs.webkit.org/show_bug.cgi?id=216349)). A Phone sending at the wrong speed without saying so would give wrong words and throw off the Clock match.
- **The Phone page converts to 16 kHz in its own code and sends that.** Rejected for now. It sends a third as much audio, about 256 kbit/s instead of 768 kbit/s per Phone. But the converter and its timing correction would move into code that runs on many different phones and browsers, where it is harder to test, and the Bench could never run it.
- **Test clips kept at 16 kHz.** Rejected. They are about a third the size, but the Bench would skip the conversion every real session goes through.
- **Test clips kept as a recipe (which AMI turns, room and noise) and rebuilt on each GPU.** Rejected. Every GPU would need the AMI recordings, about 8 GB, and rebuilding takes time on every remake. Different machines could also round the room simulation differently, adding a second kind of Card noise to the clips themselves.
- **Compressed formats that lose detail, such as Opus or MP3.** Rejected. They change the sound the Clock match and the Diarizer compare, and Phones send uncompressed samples.

## Consequences

- A full-table Test clip set takes about 6–8 GB of the Home shelf, above Tigris's free 5 GB, at about 2 cents per GB per month. The Bench warns when the Home shelf passes 15 GB, not 5 GB, so the warning still means something.
- The Bench simulates only 48 kHz Phones. A phone recording at 44.1 kHz goes through the same converter, so a 44.1 kHz case is added only if a real session shows it behaving differently.
- If real sessions show Phones struggling to upload 768 kbit/s, moving the conversion onto the Phone is a new ADR.
