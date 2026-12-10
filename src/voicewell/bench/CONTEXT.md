# The Bench

Scores this checkout's code on Test clips.

## You want, run, go to

| You want to | Run | Go to |
| --- | --- | --- |
| 1. make a new Test clip set | `scripts/bench remake` | `clip_set/` |
| 2. remake the hearings a Quick look lacks | `scripts/bench remake-hearings` | `hearings/` |
| 3. score your change | `scripts/bench` | `scoring/` |
| 3. score translation | `scripts/bench --translate` | `scoring/` |
| 4. read or change the Results file, its summary or the Watching file (then run `scripts/watching_file_types.py write`) | none; `scripts/bench` writes them | `report/` |
| watch what a Phone page showed during a Test clip of the newest Bench run | `scripts/bench watch` | `watching/` |
| change a Scenario, the Test clip set, or which Test clips a Quick look plays | none | `clip_set/` |
| change replaying, or how a Test clip is read (as heard or translated) | none | `hearings/` |
| change Translation closeness or its reference translations | none | `scoring/` |
| change a setting or key, the Mac's take-turns lock, or the checkout's code a GPU runs | none | `settings.py`, `mac.py`, `checkout.py` |
| change how the commands build the Home shelf and the Mac from settings, read the checkout's branch and commit from git, or look up the candidate build they were given | none | `from_settings.py` |

`--fitting`, given to `scripts/bench remake` or `scripts/bench remake-hearings`, makes the Fitting clip set (the
scorers' own clips, map #674, from Source meetings the Bench never uses) or hears every one of its clips, instead of
the Test clip set or a Quick look's. The Bench never plays it.

`--candidate NAME`, given to `scripts/bench remake-hearings` or `scripts/bench`, remakes or plays one candidate
build's hearings instead of today's.
