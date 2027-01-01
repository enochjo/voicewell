# 221. Nothing untyped comes in

A row of the database, a supplier's answer and the words after a command all came in with no type. mypy believes anything about such a value, so a misspelt field or a number of the wrong kind showed only as it ran.

- **Each is given its type where it comes in.** `Database.read` is told what each row is and `read_others` what a supplier's answer holds, and both check it. `parse_args` is told what was typed, which `argparse` turns into its type.
- **Money is `Cents`**, which adds only to `Cents`. Its plain number must be asked for by name, as `.count`.
- **The Front desk says whether a Phone is `Hosting` or `Visiting`.** Only `Hosting` has a Host key, so the page can't end a session for a Guest.

`read_others` passes over what we don't ask for, as a supplier may add to its answers. It refuses an answer that lacks what we do.

We rejected:

- **Cents as a `NewType`.** Python's sums give back plain numbers, so the ledger needed about 20 unchecked conversions. A class with sums of its own needs none.
- **mypy's ban on every untyped expression.** Many of its 574 finds are in the types of numpy, torch and Python's own library, which we can't mend.

The cost is that a page left open while this is launched can't read the Front desk's new answers, and must be loaded again.
