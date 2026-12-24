# 111. The session decides what every Phone shows

The session decides how every Bubble is shown, and a Phone draws what it is sent. The messages between them are written once, in `src/voicewell/session/phones/messages.py`, and the Phone page's types are made from them. So every Phone shows the same thing, and the Benchmark's Viewer draws the real Phone page (through `phone_page/page/src/shown_elsewhere.ts`) rather than a copy that would drift.
