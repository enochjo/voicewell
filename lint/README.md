# Lint rules

Safeguards for code that agents write. Ready-made tools with their makers' settings come first, and a few short rules of our own cover what they don't.

`scripts/lint` runs them all. They don't stop a push yet, as today's code breaks many of them.

| Rule | Refuses | Held by |
| --- | --- | --- |
| `python` | What Ruff's recommended set refuses | Ruff |
| `page` | What Biome's recommended set refuses | Biome |
| `types` | What strict type checks refuse, and `Any`, `cast`, `any`, `!` and unsafe `as` | mypy, TypeScript, Ruff, Biome |
| `complexity` | A function with over 10 paths in Python, or a score over 15 on the page | Ruff, Biome |
| `inputs` | A function with over 5 inputs in Python, or over 4 on the page | Ruff, Biome |
| `imports` | Files or folders that import each other in a circle | import-linter, Biome |
| `unused_code` | Code that nothing uses, or only tests do | vulture, knip |
| `copies` | The same 5 lines and 50 tokens in two places | jscpd |
| `left_running` | Work begun that nothing waits for, and whose failure nothing hears | Ruff, Biome |
| `failures` | A failure caught and dropped, and a skipped test | Ruff, Biome, `patterns/` |
| `comments` | A comment. A description of a function, class or type is fine | `patterns/`, `rules.py` |
| `effects` | React's effects outside a folder `hooks` | `patterns/` |
| `claims` | A test that checks nothing | `patterns/` |
| `length` | A file of code over 400 lines, or 600 in tests | `rules.py` |
| `adrs` | A decision record over 250 words | `rules.py` |
| `silencers` | A setting that quiets a tool | `rules.py` |

## Using them in another repo

Copy `lint/` and `scripts/lint`, install the tools, and change the folder names in `run.py`, `knip.json`, `mypy.ini` and `import-linter.toml`.
