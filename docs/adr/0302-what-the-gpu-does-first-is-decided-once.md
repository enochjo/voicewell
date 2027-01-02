# 302. What the GPU does first is decided once

A Mac once had its own rule for what waits, and another rule stopped the Diarizer whenever live words waited. With such rules, machines drift apart.

So one list orders the jobs: finish what someone has just said, tell who talks, then update live words. Each job is many short steps, and whenever the GPU is free it takes a step of the most important job waiting. A machine says only how many steps it takes at once.

A job asked for half a second ago, which is how often the Diarizer listens, counts as the most important. Without that limit, an M1 told who talks up to half a second later than before.

NVIDIA takes two steps at once. Captured calls take turns (ADR 279), in no order, so with more steps than two that would decide what comes first.
