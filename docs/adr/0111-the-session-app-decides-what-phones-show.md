# 111. The Session app decides what every Phone shows

The Session app decides how every line and Bubble is shown, and a Phone draws what it is sent; the messages between them are defined once, in the Phone link. So every Phone shows the same thing, and the Benchmark's run viewer draws the real Phone page (through `phone_page/page/src/shown_elsewhere.ts`) rather than a copy that would drift.
