# 195. A folder says who may use what is in it

Code is filed by who runs it. In `src/voicewell/`, `front_desk/` runs only at the Front desk, `session/` only on a session's GPU, and `shared/` on both; neither of the first two imports the other, which import-linter holds, so the Front desk can't come to load machine learning by accident. A module both sides need moves to `shared/`. We rejected one flat list of programs, which said nothing of which run together, and filing by kind, such as ports or commands, which spreads one job over several folders.
