# What a Test clip set is made of

No command; read by every stage.

- **Reads:** a set's files from the Home shelf, or its copy in the Mac's Bench folder.
- **Does:** says what a clip, a word and an Answer line look like; holds the Scenarios' recipes and which clips a Quick look plays (`quick_look`, the first 3 of each played Scenario); keeps and opens a set (`storage.py`).
- **Writes:** a set stage 1 composes, to the Home shelf and the Mac's Bench folder.
- **Check:** every stage's tests in `tests/test_bench.py` pass through it.
