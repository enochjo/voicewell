# Stage 1: Test clip set remaking

Run by hand, rarely: `scripts/bench remake`.

- **Reads:** the Source meetings kept on the Mac (fetched from AMI's mirror when missing) and the Scenarios' recipes in `../test_clip_set/scenarios.py`.
- **Does:** composes every Scenario's Test clips afresh, each with its Answer key. It can move a score only by making a new set.
- **Writes:** a new Test clip set on the Home shelf.
- **Checked by:** the Bench's tests compose a tiny set this way before playing it (`tests/test_bench.py`); nothing tests composing on its own.
