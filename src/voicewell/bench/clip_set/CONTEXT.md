# The Test clip set

What a Test clip set is, the Scenarios, and making, keeping and opening one. `__init__.py` lists what the other folders
may use; nothing here knows how a set is played.

Run by hand, rarely: `scripts/bench remake`. Its command is `run.py`: `main` reads the settings and plugs in AMI's
download site and the Home shelf; `remake_test_clips(...)` is the whole remake with those handed in.

- **Reads:** the Scenarios' recipes in `scenarios.py`; the Source meetings kept in the Mac's Bench folder,
  `$MAC_BENCH_FOLDER/ami/`, fetched from AMI's mirror when missing (`ami_mirror.py`, `source_meetings.py`).
- **Does:** says what a clip, a word and an Answer line look like (`definitions.py`); holds which clips a Quick look
  plays (`quick_look`, the first 3 of each played Scenario); composes every Scenario's Test clips afresh, each with its
  Answer key (`composing.py`); keeps and opens a set (`storage.py`). It can move a score only by making a new set.
- **Writes:** a new Test clip set on the Home shelf and on this Mac; prints its fingerprint.
- **Check (a person):** paste the printed fingerprint into `TEST_CLIP_SET` in `scenarios.py`; until then nothing uses
  the new set. The Bench's tests compose a tiny set this way before playing it (`tests/test_bench.py`).
