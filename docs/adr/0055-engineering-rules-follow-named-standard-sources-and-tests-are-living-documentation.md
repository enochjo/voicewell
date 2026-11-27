# 55. Engineering rules follow named standard sources, and the tests are the product's living documentation

**Status:** Today's approach, open to change by a new ADR (ADR 61).

How the code is built follows named, established sources, and the coding standards cite the source of each rule: John Ousterhout's *A Philosophy of Software Design* first, then Alistair Cockburn's ports and adapters, Steve Freeman and Nat Pryce's *Growing Object-Oriented Software, Guided by Tests*, and the testing chapters of *Software Engineering at Google*. Where a single rule comes from another established author, the standards name that author beside it. A rule with no standard source behind it is kept only when an ADR gives its reason. The standards use the field's own words (module, interface, port, adapter, fake, seam), which agents already know from millions of codebases, and keep the glossary's words for the product itself.
The tests are the product's **living documentation** (Gojko Adzic, *Specification by Example*): once a spec is closed, reading the tests' names says what the product promises. So each test checks one behaviour a person or caller would notice, is named for it as a short sentence, and writes its expected answer out by hand from the product's rules. A number the product promises, such as the 90-day refund window, is tested. A number that exists only inside the code, such as how much of a log is kept, is not. An awkward case is designed away before it is tested (Ousterhout's "define errors out of existence"). Agents left to themselves add tests with every change until the suite becomes a blob of long-named tests of edge cases and internal numbers; every rule here is aimed at one way that happens.

Well-known lint rules that catch real bugs are on from the first commit. Only the checks this project writes for itself must earn their place.

## Considered options

- **Rules grown from experience, without a named source.** Rejected. The owner can't tell which of them help.
- **Private words for these ideas (front door, plug, Real adapter, Stand-in).** Rejected. Agents had to guess what they meant, while the standard words recruit what they already know.
- **Tying each test to a numbered user story, with a cap on tests per story.** Rejected. Specs close and their numbers point nowhere; tracing requirements to tests is the practice of regulated fields and costs more than it returns here.
- **"Checks are earned" for every check, lint rules included.** Rejected. Off-the-shelf lint rules cost nothing to keep, and a clean sheet has no backlog of breaches to fix.
