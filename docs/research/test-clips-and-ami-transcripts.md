# The earlier build's Test clip set, and AMI's word-timed transcripts

Checked for issue #43 (28 November 2026), for the map in issue #41. Both facts were read directly: the Home shelf (Tigris) was listed and downloaded with read-only requests, and AMI's annotations zip was unpacked into a scratch folder outside the repo. Nothing on the Home shelf was written, changed or deleted.

## 1. Test clip set 18e74d09 is still on the Home shelf

### How the shelf was reached

`scripts/check-accounts` reaches Tigris at `https://fly.storage.tigris.dev` with three Keychain entries (`tigris-home-bucket`, `tigris-home-key-id`, `tigris-home-secret`) and a signed `curl --aws-sigv4 'aws:amz:auto:s3'` request. The same signed request, with S3's ListObjectsV2 and GetObject, was used here. No AWS CLI is installed; none was needed.

### What the Home shelf holds

The bucket has three top-level folders, and nothing else:

| Folder | Contents |
|---|---|
| `bench/test-clip-sets/` | 3 Test clip sets, each one `.tar` file |
| `copies/` | 10 `.tar.gz` files, 0.4 to 1.9 MB, 21 to 22 Nov 2026. One opened holds `records.sqlite3` and a `pictures/` folder of `.jpg`s. Not Bench material. |
| `app_logs/` | 15 `*-gpu.log` files, 10 to 13 KB each |

There are **no Recorded hearings** anywhere on the shelf: no folder for them, and no file beside any clip's audio.

The three Test clip sets, named `test-clip-set-<sha256>.tar` (the name is the set's fingerprint):

| Set | Size | Uploaded | Test clips | Two-Phone clips | Scenarios |
|---|---|---|---|---|---|
| `18e74d09…1192` | 167.0 MB | 21 Nov 2026 08:22 UTC | 100 | 67 | 5 |
| `46479d12…c8c` | 122.8 MB | 21 Nov 2026 08:19 UTC | 80 | 47 | 4 (no Phone joins mid-sentence) |
| `9ac69e69…8824` | 122.9 MB | 21 Nov 2026 03:21 UTC | 80 | 47 | 4 (no Phone joins mid-sentence) |

18e74d09 is the set `docs/research/clock-match-on-test-clips.md` measured ("the 67 two-Phone Test clips"), and it matches the issue's description.

### Layout of set 18e74d09

```
set.json                                   163 KB, the whole set's description
talking-over-each-other-1/phone-1.pcm
talking-over-each-other-1/phone-2.pcm      only in two-Phone clips
…                                          100 clip folders, <scenario-slug>-<1..20>
```

- **168 files**: 1 `set.json` and 167 `.pcm` audio files (100 `phone-1.pcm`, 67 `phone-2.pcm`). No other file kinds.
- **Audio**: headerless raw PCM, one file per Phone per clip. `set.json` gives 48,000 Hz for every Phone; the sizes fit 16-bit mono (2 bytes a sample). On that reading, each track runs 3.8 to 21.0 s (median 10.0 s), 28.9 minutes in all.
- Folder slugs: `background-sound`, `phone-joins-mid-sentence`, `short-reply`, `talking-over-each-other`, `tight-hand-over`, 20 clips each.

### What `set.json` holds

Top-level keys: `format` (`"test clip set 1"`), `recipes`, `test_clips`.

**The 5 Scenarios are named**, both as the keys of `recipes` and in each clip's `scenario` field: *Background sound*, *Phone joins mid-sentence*, *Short reply*, *Talking over each other*, *Tight hand-over*. Each has 20 clips.

**Recipes are present**, one per Scenario, stored as a JSON string. Each gives `recipe` (the code's class name: `BackgroundSound`, `PhoneJoins`, `ShortReplies`, `OverEachOther`, `HandOver`), `count` 20, a `seed`, the 10 Source meetings, Phone offset (−0.08 to +0.21 s) and drift (−100 to +100 ppm), and the Scenario's own ranges. For example, *Tight hand-over* uses a 0 to 0.4 s gap and 1.5 to 10 s lines. *Background sound* has the variations music, chatter, fan, dishes, far quiet voice and no speech. *Phone joins mid-sentence* has the variations alone and talked over.

Each of the 100 `test_clips` has:

- `name`, `scenario`, `phones` (name and sample rate)
- `layout`: the simulated room. It gives Phone positions and join times, each speaker's seat (x, y, loudness), `placed` (which stretch of which Source meeting speaker, `from_s`–`to_s`, lands at which clip second `at_s`), `sounds` (40 clips carry a background sound, e.g. source `music-fma-0003`), and `phone_clocks` (the second Phone's made-up `offset_s` and `drift_ppm`).
- `answer_key`: **present, word-timed and speaker-attributed.** It has 176 lines and 2,471 words across the set. Each line has `speaker` (e.g. `IS1001b.B`, AMI meeting plus speaker letter), `start_s`, `end_s`, `language` `en`, `text`, and `words` as `[word, start_s, end_s]` in clip time:

```json
{"speaker": "IS1001b.B", "start_s": 1.0, "end_s": 7.28, "language": "en",
 "text": "How muc how much do you get how much do you …",
 "words": [["How", 1.0, 1.17], ["muc", 1.17, 1.57], ["how", 1.57, 1.69], ["much", 1.69, 1.93], …]}
```

The Answer keys are AMI's human word timings shifted into clip time. That line is placed from IS1001b 1239.25 s, and AMI's `IS1001b.B.words.xml` has `How` at 1239.25–1239.42 and the cut-off word `muc` (`trunc="true"`) next (section 2). Answer-key lines come from all 10 meetings, from 7 (IS1001b) to 26 (ES2008a) each.

## 2. AMI word-timed transcripts for the 10 Source meetings

Source: `/Users/enochjo/github/voicewell/bench/ami/ami_public_manual_1.6.2.zip` (22.9 MB, not in git), unpacked to a scratch folder. Speaker-to-headset mapping comes from the zip's `corpusResources/meetings.xml`.

**All 10 meetings have word-level, speaker-attributed, timed human transcripts.** Each speaker letter A–D has its own file, `words/<meeting>.<letter>.words.xml`, beside `segments/<meeting>.<letter>.segments.xml`. Times are seconds from the meeting's start, so they line up with the headset `.wav`s (16 kHz mono 16-bit; EN2002a's Headset-0 runs 2,142.7 s against AMI's stated 2,142.762 s).

| Meeting | Words (excl. punctuation) | Speaker → headset, words |
|---|---|---|
| EN2002a | 7,516 | A→0 1,846 · B→1 1,350 · C→2 2,747 · D→3 1,573 |
| EN2002b | 6,002 | A→0 663 · B→1 1,258 · C→2 1,439 · D→3 2,642 |
| EN2002c | 10,595 | **A→1** 3,109 · **B→2** 4,102 · **C→3** 3,384 · D: empty file, no speaker |
| ES2002b | 6,993 | A→0 2,015 · B→1 2,084 · C→2 719 · D→3 2,175 |
| ES2008a | 2,508 | A→0 1,128 · B→1 545 · C→2 415 · D→3 420 |
| IS1001b | 4,868 | A→0 1,895 · B→1 1,385 · C→2 861 · D→3 727 |
| IS1003b | 3,760 | A→0 775 · B→1 1,010 · C→2 1,319 · D→3 656 |
| IS1009b | 6,091 | A→0 1,474 · B→1 991 · C→2 1,673 · D→3 1,953 |
| TS3003b | 4,836 | A→0 1,828 · B→1 715 · C→2 507 · D→3 1,786 |
| TS3003c | 4,588 | A→0 1,686 · B→1 1,201 · C→2 590 · D→3 1,111 |
| **Total** | **57,757** | |

"A→0" means speaker A's words belong to `<meeting>.Headset-0.wav`. Every mapped headset file exists in `bench/ami/audio/`.

### Gaps and quirks

- **EN2002c has three speakers, not four.** `meetings.xml` lists only A (channel 1), B (channel 2) and C (channel 3), with AMI's note: "Audio files 1,2, and 3 are used, but these were transcribed as 0,1 and 2". So here the letters do *not* follow the headset numbers: A→Headset-1, B→Headset-2, C→Headset-3. `EN2002c.D.words.xml` exists but is empty, and there is no Headset-0 to go with it. Nothing is missing.
- In every other meeting, the letters map in order: A→Headset-0, B→1, C→2, D→3.
- **Two untimed words**: ES2008a speaker A's last two words, `Mm` and `'kay`, have no start or end time. Every other word in the 10 meetings is timed.
- Punctuation is its own `<w punc="true">` with a zero-length time, and is left out of the counts above. Cut-off words carry `trunc="true"` (e.g. `muc`).
- Besides `<w>`, the files mark non-words with times: 1,502 `<vocalsound>` (laughs, coughs), 245 `<gap>`, 1,648 `<disfmarker>` (where a disfluency breaks off) and 13 `<transformerror>` (all EN2002c).

### Sample of the format (`words/IS1001b.B.words.xml`)

```xml
<w nite:id="IS1001b.B.words0" starttime="27.85" endtime="28.15">Hello</w>
<w nite:id="IS1001b.B.words1" starttime="28.15" endtime="28.15" punc="true">.</w>
<gap nite:id="IS1001b.B.words2" starttime="33.164" endtime="34.868"/>
<vocalsound nite:id="IS1001b.B.words3" starttime="54.712" endtime="57.125" type="other"/>
<w nite:id="IS1001b.B.words4" starttime="120.45" endtime="120.63">Make</w>
<w nite:id="IS1001b.B.words5" starttime="120.63" endtime="120.69">a</w>
<w nite:id="IS1001b.B.words6" starttime="120.69" endtime="121.17">start</w>
```

## Sources

- Home shelf listing and objects: Tigris S3 API, ListObjectsV2 and GetObject, read-only, 28 Nov 2026.
- `set.json` inside `bench/test-clip-sets/test-clip-set-18e74d09….tar`.
- AMI Meeting Corpus manual annotations 1.6.2: `words/*.words.xml`, `corpusResources/meetings.xml`.
- `scripts/check-accounts` (how Tigris is reached), `GLOSSARY.md` (Home shelf, Test clip set, Answer key, Recorded hearing).
