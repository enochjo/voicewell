# 79. The Front desk asks sit in Renting apart from GPU startup, which production lacks until it is built

**Status:** Today's approach, open to change by a new ADR (ADR 61). It amends ADR 42: the asks' definitions, both their ends and the Front desk's port to a session's GPU live in Renting's own package for the Front desk asks, not in GPU startup. The rest of ADR 42 stands. ADR 83 amends it: GPU startup, as far as a session needs it, and the Front desk's port to a session's GPU are one port, Session GPUs, apart from the asks' package; production still has no adapter for it.

GPU startup is not built yet: nothing gets a rented GPU running a session, and there is no Boot token or Startup step. The package ADR 42 called GPU startup held only the Front desk asks, so it is named after them, and GPU startup, as far as a session needs it, is one port Renting asks after renting a session's GPU: that GPU gets its Session app running.

That port has one adapter, on the Mac, which builds the session's program in the Mac's own program, as the Mac always has. Production has none yet, so the Front desk answers a start with StartFailed, saying sessions can't start yet, before renting anything. When GPU startup is built, it becomes production's adapter, and its part that runs on the GPU before the app's software is installed (ADR 42) sits with it.

We chose this because every start in production rented a real GPU that was never told to run a session, waited 10 minutes for it, failed, and billed the owner, and anyone could do it without signing in (#311).

## Considered options

- **Keep renting in production, and end the GPU at once.** Rejected. It still bills each start and tells the person nothing true.
- **A production adapter that refuses.** Not taken. Renting must know before renting that nothing can start, so the adapter would need a flag Renting reads first, the same switch as having none, and a start method nobody calls. Having no GPU startup says it plainly, and real GPU startup is handed in where there is none today.
- **Leave the asks in a package named for GPU startup.** Rejected. The name promised a job the package didn't do.
