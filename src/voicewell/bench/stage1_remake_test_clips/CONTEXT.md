# Stage 1: Test clip set remaking

Run by hand, rarely: `scripts/bench remake`. Its command is `run.py`: `main` reads the settings and plugs in AMI's
download site and the Home shelf; `remake_test_clips(...)` is the whole stage with those handed in.

- **Reads:** the Scenarios' recipes in `../_shared/test_clip_set/scenarios.py`; the Source meetings kept in the Mac's Bench folder, `$MAC_BENCH_FOLDER/ami/`, fetched from AMI's mirror when missing.
- **Does:** composes every Scenario's Test clips afresh, each with its Answer key. It can move a score only by making a new set.
- **Writes:** a new Test clip set on the Home shelf and on this Mac; prints its fingerprint.
- **Check (a person):** paste the printed fingerprint into `TEST_CLIP_SET` in `../_shared/test_clip_set/scenarios.py`; until then nothing uses the new set. The Bench's tests compose a tiny set this way before playing it (`tests/test_bench.py`).
