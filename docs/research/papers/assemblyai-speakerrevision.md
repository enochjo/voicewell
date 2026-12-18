# AssemblyAI SpeakerRevision, and why it was removed

- **Authors, year:** AssemblyAI (vendor blog post, changelog and streaming diarization docs), 2026
- **Link:** <https://www.assemblyai.com/blog/introducing-speakerrevision>
- **Local copy:** see the snapshots below
- **Theme:** live diarization and label revision
- **Read in full:** blog and changelog yes; the docs page (mostly page code) searched, not read line by line, 18 Dec 2026

## What they did

A live transcription vendor's streaming API once sent corrected speaker labels at session end, and optionally at a set interval (5 minutes recommended, 2 minutes the minimum), for turns whose speaker changed. Snapshots: [blog](assemblyai-speakerrevision-blog.html), [changelog](assemblyai-changelog.txt), [streaming diarization docs](assemblyai-streaming-diarization-docs.html).

## Key numbers

- Vendor's own claims, on unnamed test sets: the final pass added about 400 ms; error 17.67% (−24% relative); false extra speakers −84%.
- Changelog, 13 Nov 2026: "A new streaming diarization backend is now live… speaker labels are final the moment a turn ends. Live labels are now more accurate than the old post-revision labels were. As a result, `SpeakerRevision` messages are no longer sent."
- Current docs, listed as a beta limitation: turns with less than about 1 s of audio are labelled "PENDING", because so little audio could make one speaker look like several; "the first 1–2 turns of a session may be misassigned".

## Live or offline

Yes.

## What it means for Voicewell

The changelog ties the removal to a new live backend whose labels are final when a turn ends and more accurate than the old revised ones; the blog's removal notice (dated 17 Nov) gives no reason. Nothing is said about flicker or users. Their short-turn rule holds short speech back from getting a person of its own; whether PENDING turns are resolved later isn't stated.

## Not verified

The vendor's figures can't be checked.
