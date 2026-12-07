# What more than one Bench stage uses

No command; every stage reads from here, and nothing here reads a stage.

- **Reads:** the Home shelf, the Mac's Bench folder and the keys handed in from the Mac's Keychain, as `settings.py` names them; this checkout's git.
- **Does:** holds what is the same every run:
  - `test_clip_set/`: what a clip set is, the Scenarios, which clips a Quick look plays, and saving and opening a set. Stages 1, 2, 3.
  - `replay/`: playing a clip back from its Recorded hearing, the Hearings shelf, translating. Stages 2, 3.
  - `settings.py`: every setting and key the Bench reads, in one place.
  - `mac.py`: the Mac as the Bench sees it, a run's folder name and time as said, and taking turns, so two runs don't swamp an 8 GB Mac.
  - `command_line.py`: the commands' shared help, which prints the map's routing table (`../CONTEXT.md`), and how much they log on the Mac.
  - `checkout.py`: which code this is (branch, commit, unsaved edits), and packing it for a rented GPU.
  - `stopped.py`: the plain-English "can't go on, here's why" error.
- **Writes:** nothing of its own; it keeps a set and its hearings where a stage asks.
- **Check:** every stage's tests in `tests/test_bench.py` pass through it; `scripts/check --fast` holds it as the bottom layer under the stages.
