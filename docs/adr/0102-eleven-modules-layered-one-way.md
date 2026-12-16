# 102. Eleven deep modules, layered one way

The app is eleven modules, each offering a whole job through a small interface: the Phone page, the Phone link, Hearing, the Transcript, Bubbles, the Session app, Group voices, Accounts and Groups, Credits, Renting and the Benchmark. Each module uses only those below it and owns its data, log entries and settings. Each outside system is reached through a port inside the one module that uses it. The Phone page is TypeScript; the rest is Python.

We chose this so a change stays inside the module it belongs to.
