# 88. A fake is imported from its own module, so no deployed program loads one

**Status:** Today's approach, open to change by a new ADR (ADR 61). It amends ADR 39: a port's fake still sits beside the port, in the module that owns it, but is no longer offered through that module's interface. The rest of ADR 39 stands.

A port's fake lives in a module of its own beside the port, named `fake`, and a test imports it from there. The interface of the module owning the port offers the port, its definitions and what the rest of the app uses, never the fake. So Renting offers neither the fake RunPod nor the fake Session GPUs, and the shared clock does not offer the stepped clock. A check holds it: the Front desk's program, as deployed, loads no module named `fake`.

The Bench's own interface still offers the Bench's fakes, as no deployed program loads the Bench, and each is loaded only when a test asks for it (ADR 72).

We chose this because an interface that offered its fake loaded it with everything else, so the Front desk, deployed for the Host, loaded the fake RunPod, the fake Session GPUs and the stepped clock: test code in the live program, which nothing stopped a startup from building by mistake. Importing a fake from its own module keeps the one place to look for it that ADR 39 wanted, and the check makes the rule hold.

## Considered options

- **Keep offering the fakes through the interfaces, and leave the fake modules out of the Front desk's image.** Rejected. The Front desk would fail to start, as its interfaces import them, and an image list is easy to get wrong with no check to say so.
- **Load each fake through the interface only when asked, as the Bench does.** Not taken. It keeps the fakes out of the deployed program, but adds a loader to every interface for what a test import already does.
