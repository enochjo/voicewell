# 195. A folder says who may use what is in it

Code is filed by who runs it. In `src/voicewell/`, `front_desk/` runs only at the Front desk, `session/` only on a session's GPU, and `shared/` holds what several programs use. Neither of the first two imports the other, which import-linter holds, so the Front desk can't come to load machine learning by accident. Renting GPUs has a folder of its own, `gpus/`, as the Front desk and the Benchmark both rent and a session never does. So has the Phone that code plays, `played_phone/`, as the faked Voicewell, the Benchmark and a session's Tests all play one and nothing deployed does.

We rejected one flat list of programs, which said nothing of which run together, and filing by kind, such as ports, commands or startups, which spreads one job over several folders. `startups/` was such a folder, and went: what starts a program sits with the program.
