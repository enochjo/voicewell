# The 20 rules as checks

Where this differs from the list in #1307, this is right.

Every rule is deterministic: the same code always gets the same pass or fail. Most are lint rules, either built into a tool or custom. The rest are type checking, mutation testing (rule 19) and the gate that runs them all (rule 20). No check has an exceptions file, and none can be silenced. Where a rule's words allow two readings, the stricter one is used.

**Ran** means tried on throwaway files on 24 December 2026, with mypy 2.4.1, ruff 0.17.6, TypeScript 7.0.2, Biome 2.6.9, Stryker 10.2.0, Vitest 5.1.2 and import-linter 2.6. **Read** means taken from official docs. A custom lint rule with no such mark is designed here and not written yet.

## Summary

| Rule | Refuses | Held by |
| --- | --- | --- |
| 1 Rules and edges | A deciding file that imports or names anything off a short pure list, waits, changes its inputs, or has a public function that returns nothing | A custom lint rule. In TypeScript also a compiler project with no browser names |
| 2 Imports | Any circle of files or of folders, type-only imports included | A custom lint rule. Biome `noImportCycles` and import-linter as a second net |
| 3 Paths | Over 6 in a function, over 15 with its own private helpers | A custom lint rule |
| 4 Inputs | Over 3, counting the fields of an options object. Over 8 for a constructor, of which at most 3 aren't ports | A custom lint rule |
| 5 Public names | Over 10 public functions and methods in a file | A custom lint rule |
| 6 Pass-through | A body that comes down to one call given only the function's own inputs | A custom lint rule |
| 7 Unused code | A name not reached from a program's start without going through a test | A custom lint rule, on the type checkers' references |
| 8 Copies | 6 identical lines in two places, or two functions the same but for local names | A custom lint rule |
| 9 Named types | A bare number input, two inputs of one bare type, or a named type made in the wrong file | A custom lint rule, plus private constructors in TypeScript |
| 10 Escapes | `Any`, casts, `!`, guards outside edges, and any value whose inferred type is `Any` | Type checking with mypy and TypeScript, Biome, and a custom lint rule that reads both type checkers |
| 11 Flags | A literal true or false given to our own input, or a mode every caller fixes | A custom lint rule |
| 12 Defaults | Any input or field a caller may leave out, with no exemption | A custom lint rule |
| 13 Fixed data | A record that isn't frozen, or a field whose type can change | A custom lint rule |
| 14 Effects | React's effects outside `hooks/`, by any route, and thin wrappers inside it | A custom lint rule. Biome `noRestrictedImports` as a second net |
| 15 Comments | Every comment. Every docstring over 2 lines or not on a public name. Every number with no reason | A custom lint rule |
| 16 ADRs | A decision record over 250 words | A custom lint rule |
| 17 Unused text | Any statement that is only a value | A custom lint rule. ruff `B018` and Biome `noUnusedExpressions` as second nets |
| 18 Silencers | Any silencing comment, setting, decorator, skipped test or swallowed failure | A custom lint rule |
| 19 Tests that notice | A changed deciding line that can be broken with no test failing | A custom mutation testing tool for Python. Stryker plus statement coverage for TypeScript |
| 20 The gate | A push that fails any check, and a merge whose Tests are red | `scripts/check` before each push, and `scripts/merge` |

## The repo shape the checks need

A lint rule must know what each file is from its path alone. These are the only places the checks fix. Everything else is free.

| Kind | How a program knows it |
| --- | --- |
| Deciding file | Every code file that is none of the kinds below. This is the default, so a new file starts under the strictest rules |
| Edge file | Named in one list, which is part of the check. Each entry says `reach` or `parse` |
| Reach edge | Talks to the outside: network, database, clock, randomness, files, processes, the browser, or a program's start and main loop |
| Parse edge | Turns outside data into named types. It is pure, so rule 19 still breaks its lines |
| View | Any `.tsx` file. It may define only components |
| Hook | Any file in the one folder named `hooks` |
| Test | `test_*.py`, `*.test.ts`, `*.test.tsx` |
| Fake | `fake_*.py`, `*.fake.ts`. Each class in it must implement a port |
| Port | A Python `Protocol`, or a TypeScript interface with only methods |
| Generated | Any file in a folder named `generated` |
| Tuned numbers | `tuned.toml`, one per program |
| Decision record | `docs/adr/*.md` |

Checks on the shape itself:

- **Every kept file has a known kind.** Allowed code is `.py`, `.ts`, `.tsx` and `.css`. A `.js`, `.mjs`, `.sh` or `.ipynb` file, or a script written inside HTML, is refused. So code can't move to a file no check reads.
- **Generated files are made again and compared byte for byte.** So hand-written code can't hide there.
- **An edge entry must be true.** A listed file that touches nothing outside and parses nothing is refused. So is a listed file that doesn't exist.
- **Each function in a reach edge must itself name something outside.** If it doesn't, it must move to a deciding file.
- **A reach edge may not use `<`, `>`, `<=`, `>=` or arithmetic.** Comparing amounts is deciding.
- **Shipped code never imports a test or a fake.**
- **SQL may not decide.** SQL text may stand only in the store's edge files, written whole and never built from pieces. The check parses it, and refuses `CASE`, triggers, views, arithmetic, and any comparison but `=` with a column or an input. `CHECK`, `UNIQUE` and foreign keys are allowed in tables, as they can only refuse.
- **Commands have no file ending.** A file with none must start with `#!` and run Python, and is read as a `.py` file.
- **The checks obey the rules too.** They are code in the repo like any other.

## Contradictions, and code that satisfies both sides

| Rules | The clash | The way out | Tried? |
| --- | --- | --- | --- |
| 9 and Python money | Taking one `Cents` from another gives a plain `int`. mypy refuses it as a `Cents` | The file that defines `Cents` offers `minus`, which returns `Cents(held - spent)`. That isn't a pass-through, because it hands on a sum | Ran, passes |
| 9, 10 and TypeScript money | The file defining a branded number needs `as` or a guard to make one. Rule 10 forbids `as`, and allows guards only in edge files | Make it a class with a private constructor. `minus` calls `new Cents(...)` inside the class. The compiler then stops anyone else making one | Ran, passes |
| 9 and an edge holding a number | A TypeScript edge has a JSON number, but no public function may take a bare number | `Cents.read(text)` takes one text. The edge gives it `String(value)` | Ran `read` itself, not the JSON step |
| 9 and tests | Tests may not make named types either | Tests read them from text with the same reader the edge uses: `read_cents("5")` | Ran, passes |
| 9, 1 and tuned numbers | A deciding file may not make `Seconds(3.5)`, and may not import the edge that can | Tuned numbers live in `tuned.toml`. A parse edge reads them, and they reach deciding code inside the state it is given | Ran the reader, passes |
| 3 and many events | A `match` over 6 or more kinds of event is over 6 paths | Python: each event record has a `change(now)` method. TypeScript: a table typed by the event's kind, read through a generic function | Ran both, pass. The same table without the generic is refused by the compiler |
| 1 and 14 | A view needs hooks, but hooks reach the outside | Views may import `hooks/` and no other edge. Views may define only components, so rules can't gather there | Designed |
| 4 and React | A component with 4 named props breaks the limit once props are counted | Give it one record that deciding code returns, and one `send` function | Designed |
| 11 and taps | A button always sends the same event, which looks like a fixed mode | An event is a record, not a mode, when its union has at least one member with a field. `send` is a function handed in, so its callers aren't all known | Designed |
| 10 and pytest | A bare `@pytest.fixture` has an inferred `Any`, so mypy refuses it | Write `@pytest.fixture()`. mypy passes that | Ran |
| 10 and regular expressions | `found.group(1)` and `found[1]` are typed `str \| Any` | Capture groups only in parse edges. Elsewhere use text methods | Ran, both are caught |
| 10 and 18 | Edge files need a looser mypy setting, which looks like a silencer | The settings stay the same for every file. A custom lint rule runs mypy with the strict options and drops only inferred-`Any` lines in listed edge files | Ran the options, not the filter |
| 13 and lookups | No dictionary in a record | Hold a tuple of pairs, and build a dictionary inside the function that looks things up | Designed |
| 1, 10, 13 and sound | Matching clocks and reading words are arithmetic on arrays. An array can change, and NumPy's own types contain `Any` | A record holds sound as `bytes`, which can't change. A private helper reads it with `np.frombuffer`, which gives an array that refuses changes and copies nothing. A small typed stub names the few NumPy functions used, with no `Any` | Ran, passes mypy's strictest options |
| 4 and wide records | A Receipt has more than 3 facts | Rule 4 counts functions someone wrote. A record's own generated constructor isn't one, unless the record is an options object as defined below | Designed |
| 6 and `map` | `xs.map((x) => read(x))` is a pass-through, though `map` hands over extra values | Give `read` itself. If it would misuse the extra values, use a `for` loop | Designed |
| 19 and unbreakable lines | Some changes make no difference, so no test can notice them | The code is rewritten until the change matters, such as using `max` in place of an `if`. There is no exemption | Reasoned |

## Words used by several checks

- **Public name:** in Python, a name with no leading `_`, defined at the top of a file or in a class. In TypeScript, anything exported, and any member of an exported class not marked `private` or `#`. Double-underscore methods written by hand are public. A top-level name bound to a lambda is a function.
- **Input:** each parameter except `self`, `cls` and TypeScript's `this`. If a parameter is an options object, each of its fields is an input instead.
- **Options object:** an object type written in the signature. Also a named record that exactly one function takes, that no function returns, and that no field, union or collection holds.
- **Bare type:** `str`, `int`, `float`, `complex`, `bool`, `bytes`, `Decimal`, and TypeScript's `string`, `number`, `bigint`, `boolean`. An alias of one is bare. So is one inside `| None`, a tuple or an array. A fixed set of texts isn't bare.
- **Bare number:** any of those that holds a number, so not text, bytes or true/false.
- **Named type:** a `NewType`, a record with exactly one bare field, or a TypeScript class with a private constructor and one private field. So a one-field record such as `Heard(words: str)` counts as one, and only its defining file or an edge may make it.
- **Record:** a dataclass, a `NamedTuple`, or a TypeScript object type or interface that has fields.
- **Mention:** a use the type checker ties to that exact definition. Matching by spelling isn't enough.

---

## 1. Rules and edges

**Refuses.** In a deciding file:

- An import of anything but another deciding file or a module on the pure list. In Python the list starts as `dataclasses`, `enum`, `typing`, `collections.abc`, `math`, `decimal`, `fractions`, `itertools`, `functools`, `re`, `string`, `unicodedata`, `datetime` without `now`, `utcnow` and `today`, `numpy` without its random and file functions, and `pyctcdecode`. In TypeScript no outside library is on it. Views may also import `react` types and `hooks/`.
- These names: `open`, `print`, `input`, `eval`, `exec`, `compile`, `globals`, `locals`, `vars`, `getattr`, `setattr`, `delattr`, `hash`, `id`, `__import__`, `__dict__`, `object.__setattr__`. In TypeScript: `Date`, `Math.random`, `Intl`, `globalThis`, `eval`, `Function`, `Reflect`, `Proxy`, `import()`.
- `async`, `await`, `global`, `nonlocal`, or a top-level value that can change.
- A public function that returns nothing, or has an input whose type rule 13 wouldn't allow in a record. Functions and ports aren't allowed types, so a clock can't be handed in. A view may take a function that returns nothing.
- An assignment to a field or an index of anything the function didn't make itself.

**Held by.** A custom lint rule, using the type checkers to tell what each name really is. In TypeScript, deciding files are also their own compiler project with `lib: ["es2023"]` and `types: []`.

Ran: with that setup the compiler refuses `fetch`, `setTimeout`, `console` and `window`. It still allows `Date`, `Math.random`, `Intl` and `globalThis`, so a custom lint rule must refuse those. TypeScript 7 has an API, `typescript/unstable/sync`, which correctly found `Date` and `Math.random` in the lab. Its name says it may change, so its version is pinned.

```python
def after(now: Session) -> Session:  # bad
    return replace(now, ended=time.time())


def after(now: Session, happened: Ended) -> Session:  # good
    return replace(now, ended=happened.at)
```

**Ways round.**

- *Hand in the clock as a function.* Closed by the input types.
- *Put the logic in an edge file.* Partly closed by the four edge checks above. **A lint rule can't tell whether an `if` left in an edge file is a rule of the product or part of reaching the outside.**
- *Rely on the order of a set of texts, which changes between runs.* Closed: looping over a set in deciding code is refused unless it goes straight into `sorted`.

## 2. Imports

**Refuses.** Any circle in the graph of files, and any circle in the graph of folders. An edge from a folder to its own parent or child counts. Imports for types only count. So do imports inside a function.

**Held by.** A custom lint rule, for both languages. import-linter's `acyclic_siblings` caught a circle between two folders whose files had none, with one import hidden inside a function (ran). Biome's `noImportCycles` needs `ignoreTypes: false`, because by default it skips type-only imports (ran with it off, and read the default).

```python
# bad: bubbles/show.py imports phones.send, and phones/list.py imports bubbles.count
# good: both import people/names.py, which imports neither
```

**Ways round.** *`importlib`, `__import__`, `import()` or `require`:* refused in every file. *`TYPE_CHECKING`:* the name is refused everywhere, as it also hides code from mypy. *Passing on names through an `__init__.py` or `index.ts`:* refused, so an import always points at the file that defines the name.

## 3. Paths

**Refuses.** A function with over 6 paths. A function whose group has over 15.

Count from 1. Add 1 for each:

- `if`, `elif`, one-line `if`, and `if` guard on a `case`
- `for`, `while`, `do`, and each comprehension loop and filter
- `except` or `catch`
- `case`, except a bare catch-all or `default`
- `and`, `or`, `&&`, `||`, `??`, and `&&=`, `||=`, `??=`. A chain of three values adds 2

`?.`, `else`, `finally` and `|` inside a pattern add nothing, because #1306 doesn't list them. Lambdas and nested functions are counted on their own.

**The group** is the function plus every private or nested function mentioned only from inside the group, worked out until nothing more joins. Its count is the sum of its members' counts, each starting at 1. A mention without a call counts.

**Held by.** A custom lint rule. No existing tool counts this way.

Ran: a rough version that matches by name, on today's 1,147 Python functions outside tests and fakes. 113 groups are over 10, 69 over 15 and 52 over 20. So 15 bites, but 94% of today's functions already pass it.

```python
def fee(plan: Plan) -> Cents:      # bad: 7 paths, one for each of 6 ifs
def fee(plan: Plan) -> Cents:      # good: 1 path
    return plan.fee()
```

**Ways round.** *Pick by index, `(a, b)[x > 1]`, or by a table with `True` and `False` keys:* both refused. *`contextlib.suppress`:* refused by rule 18. *Move helpers to another file and make them public:* not closed. The 15 covers private helpers only, and most functions in any program have a single caller, so counting public ones would count whole programs. It costs the author a public name under rule 5.

## 4. Inputs

**Refuses.** Over 3 inputs, with options objects opened up. A constructor may have 8, but at most 3 may be anything other than a port. Applies to every function, private ones and tests included.

**Held by.** A custom lint rule. ruff `PLR0913` and Biome `useMaxParams` don't open options objects.

```ts
export function Bar({ name, cents, open, send }: { readonly name: Name; /* 3 more */ }) // bad: 4
export function Bar({ shown, send }: { readonly shown: BarShown; readonly send: Send })  // good: 2
```

**Ways round.** *Name the options object:* closed by the definition above. *`*args`, `**kwargs` or a rest parameter:* refused by rule 12. *A bare tuple of unlike things:* each item counts as an input. *A function that returns a function, to take inputs in two goes:* the inner function's inputs are added to the outer's.

## 5. Public names

**Refuses.** A file with over 10 public functions and methods. Properties, port methods, hand-written constructors and exported arrow functions count. Methods of a private class count too. Tests and fakes are skipped.

**Held by.** A custom lint rule.

```python
# bad: rooms.py with 11 functions that have no leading _
# good: rooms.py with 6, and seats.py with 5
```

**Ways round.** *Exporting an object or record that holds functions:* each function in it counts. *Giving a function a second name:* refused by rule 6.

## 6. Pass-through

**Refuses.** A function with at least one input whose body comes down to one call, where every argument is one of its own inputs, unchanged.

To find what the body comes down to, first remove: the docstring, `await`, `return`, `yield from`, brackets, spreads, a `try` around the whole body, and any local name used once. Order, keyword names and leaving some inputs out don't matter. Calling a method on an input counts, as does `self.x.f(a)`. So does making a record, and a component that returns one element. An argument that is a sum, a field of an input or a constant isn't "its own input", so that function passes.

Skipped: functions with no inputs, functions in reach edges, and fakes. A dispatcher needs no exemption, as it has more than one call.

**Held by.** A custom lint rule. ruff `PLW0108` covers only lambdas, and flagged one in the lab.

```python
def pay(who: Person, cents: Cents) -> Receipt:  # bad
    return charge(who, cents)


def pay(who: Person, cents: Cents) -> Receipt:  # good
    return charge(who, minus(cents, who.credit))
```

**Ways round.** *A second name, `pay = charge`, or `functools.partial`:* refused for our own functions. *Exposing the inner function:* a lint rule can't see that an inner name was only just made public, but rules 5 and 7 still limit it. *Adding a pointless constant:* not refused here. Rule 11 refuses the constant if it is a flag or a mode.

## 7. Unused code

**Refuses.** Any function, class, method, field, constant, type, enum member or input that can't be reached by following mentions from a program's start, without passing through a test. Also a public name nothing outside its file mentions, which must be private. In tests and fakes, a name no test reaches.

Starts are the entry points in `pyproject.toml`, the page's main file, the one file that the browser loads by address to read the mic, and the tools' config files. A name's own body, an import and a re-export aren't mentions. Setting a field isn't a use of it. Reading it is.

Names a tool calls are a closed list in the check: double-underscore methods, `test_*`, `pytest_*`, `process` in the mic's file, and the config's default export. A method that implements a port is used if the port's method is.

**Held by.** A custom lint rule. In TypeScript it uses `getReferencedSymbolsForNode` and `getSignatureUsage`, and the second found every use of a function in the lab (ran). In Python it reads mypy's own syntax tree, which gave the full name of a called function (ran). Reading methods and fields that way isn't tried yet. vulture and knip work by spelling or by export, so they miss cases.

```python
def cents_left(...): ...   # bad: only test_money.py calls it
def cents_left(...): ...   # good: turns.py calls it, and main reaches turns.py
```

**Ways round.** *Reaching a name through text, as in `getattr(x, "name")`:* refused in every file. *A dead function calling another:* closed by starting from the entry points. *A call in a branch that never runs:* mypy's `warn_unreachable` and TypeScript's `allowUnreachableCode: false` find some of these. **No check can find all code that never runs.**

## 8. Copies

**Refuses.** The same 6 lines in a row starting at two different places, in one file or two. First drop blank lines, leading and trailing spaces, and every line of an import, found with the parser. Applies to all kept text files, tests and documents included. Generated files and lock files are skipped.

**Held by.** A custom lint rule.

**Ways round.** *Rename a variable:* a second test refuses two functions of 6 lines or more whose syntax trees are the same once local names are numbered in order. *Join or split lines:* the formatter alone decides layout. That needs ruff's `skip-magic-trailing-comma = true` and Biome's `expand: "never"`. Both undid a hand-made layout in the lab (ran). *Change the order of lines:* not closed. **Whether two different pieces of code do the same job can't be decided by any lint rule.**

```python
# bad: the same 6 lines that build a receipt, in web.py and mail.py
# good: receipt.py builds it, and both call it
```

## 9. Named types

**Refuses.**

- A public function with an input that is or holds a bare number. This includes edge files, private-class methods, port methods and function types in a public signature.
- A public function with two inputs that share a bare type.
- A record with a field that is a bare number, or two fields that share a bare type, because making a record is calling a public function. The one field of a named type is allowed.
- Making a named type outside its defining file or an edge file.

Tests and fakes aren't skipped, because the rule doesn't skip them.

**Held by.** A custom lint rule. In TypeScript the private constructor also makes the compiler refuse it: `new Cents(5)` elsewhere, an object shaped like it, and `Seconds` given as `Cents` were all refused (ran).

```python
def charge(cents: int, seconds: int) -> Receipt: ...  # bad
def charge(cents: Cents, spoken: Seconds) -> Receipt: ...  # good
```

**Choices that matter.**

- A Python `NewType` over a number still lets `cents < seconds` pass mypy. A frozen record with one field makes mypy refuse it. Both ran. The rule allows either. The record is safer, the `NewType` lighter.
- In TypeScript use `private readonly amount`, never `#amount`. Vitest's `toEqual` and `toStrictEqual` both called two different `#amount` values equal, so a test would pass on wrong money (ran). The check refuses `#` fields in named types.
- `held["amount"]` gets past TypeScript's `private` (ran). The check refuses reading a member by a fixed text.
- A numeric `enum` accepts any number (ran), so numeric enums are refused.

**Ways round.** *`make = Cents` or `map(Cents, xs)`:* outside the allowed files, the name may appear only in a type. *`type Money = number`:* aliases are followed. *Pass a number as text:* one text input is allowed, so `f("5")` passes the rule. The check refuses a literal text of only digits given to our own functions outside tests. *A vague named type such as `Number1`:* **whether a name says the right thing can't be decided by any lint rule.**

## 10. Escapes

**Refuses.**

- Everywhere, Python: `Any` in any form, `cast`, `TYPE_CHECKING`, `no_type_check`, `@overload`, and a type written as text.
- Everywhere, TypeScript: `any`, `as` except `as const`, `<T>value`, `!` after a value, `declare`, `Function`, `{}` as a type, and overloads. Renaming in an import and `as` inside a mapped type aren't assertions, so they pass.
- Outside edge files: `object` and `unknown` in a signature or field, `TypeGuard`, `TypeIs`, `value is X`, `asserts value`, and any expression whose inferred type is or contains `Any`.
- Outside edge files: naming the result type in `querySelector<T>` and similar library calls, which is a cast in disguise.

**Held by.**

- Python: mypy `strict`, plus `disallow_any_explicit`, `disallow_any_expr`, `disallow_any_decorated` and `disallow_any_unimported`. Ran: `async` code, enums, `replace` and `asyncio.gather` all pass these.
- **mypy alone isn't enough.** `made: Rec = json.loads(text)` passes every one of those options (ran). A custom lint rule reads the type mypy gave each expression, and caught it (ran). It also caught `str | Any`, once told to look inside unions.
- TypeScript: `strict`, Biome `noExplicitAny`, `noNonNullAssertion` and `noUnsafeTypeAssertion`. The last is in Biome's nursery group, so a custom lint rule holds the same rule in case it changes. For inferred `any` a custom lint rule asks the type checker, and it caught `const one: Rec = JSON.parse("{}")` (ran).

```ts
const said: Rec = JSON.parse(text);          // bad in a deciding file
const said: Rec | Refused = readRec(text);   // good, readRec is in a parse edge
```

**Ways round.** *Untyped libraries:* `ignore_missing_imports` is refused by rule 18. Write a stub file, which follows the same rules. *`functools.cache` and `reduce` with a lambda:* mypy refuses both outside edges (ran), so write a loop. *A guard in an edge that lies:* **a lint rule can't tell whether a guard's test proves what it claims.** Rule 19 breaks each line of parse edges, which finds guards that test nothing.

## 11. Flags

**Refuses.**

- Any call that gives a literal `True` or `False` to an input of our own function whose type can be true or false. Tests count as callers. A name bound to a literal counts as the literal. So does JSX's `<Row open />`, and a literal inside a record, tuple or dictionary written in the call.
- A mode input for which every caller outside tests gives a fixed value. A mode input is true/false, an enum, a fixed set of texts, something that may be `None`, a union of records with no fields, or a bare type. A fixed value is a literal, an enum member or a constant. One caller is enough. A function with no known caller is left to rule 7.

A library's own flags, such as `frozen=True`, aren't our inputs.

**Held by.** A custom lint rule, using the type checkers to find callers. TypeScript's `getSignatureUsage` gives the call for each use (ran). ruff `FBT003` flags `shout("a", True)` but not `shout("a", loud=True)` (ran), so it isn't enough.

```python
show(bubble, faded=True)  # bad
show_faded(bubble)  # good
show(bubble, faded=bubble.age > now.limit)  # good
```

**Ways round.** *A two-value enum or text instead of a flag:* closed by the second part, unless callers differ. If one caller fixes `FAST` and another fixes `SLOW`, every caller passes a fixed value, so it is still refused. *Store the function in a variable first:* a mention that isn't a call, an argument, a prop or a field is refused. *`not False` or `1 == 1`:* an expression made only of literals counts as a literal. *Hand it to something that takes a function:* not closed. That use counts as one unknown caller, or no event handler could pass.

## 12. Defaults

**Refuses.** Any default on a parameter. `?` on a parameter, prop or field. A default when unpacking an object. `*args`, `**kwargs` and rest parameters. A default on a record's field, `default_factory` included. `Partial`, `NotRequired` and `total=False`.

There is no exemption for saved records, because no code reads an older shape.

**Held by.** A custom lint rule. No tool refuses all defaults.

```python
def wait(seconds: Seconds = SHORT) -> None: ...  # bad
def wait(seconds: Seconds) -> None: ...  # good
```

**Ways round.** *`X | None`, with `None` meaning "use the default":* the caller must still write `None`, so nothing is left out, and rule 11 refuses it if every caller does. **Whether `None` is a real case or a hidden default can't be decided by any lint rule.** *Two functions, one filling in the value for the other:* allowed. It is the fix the rule wants.

## 13. Fixed data

**Refuses.**

- A dataclass without `frozen=True`. `TypedDict`, and any other library's record type.
- A field whose type isn't on this list, looked at all the way down: bare types, named types, enums, `None`, `tuple`, `frozenset`, `datetime` types, and other frozen records. In TypeScript: bare types, fixed texts, `readonly` arrays and tuples, `ReadonlySet`, `ReadonlyMap`, and object types that pass this rule. Views may also have function props.
- A TypeScript field or index signature with no `readonly`, including types written in place, and `-readonly`.
- In a deciding file, a class that is none of: record, enum, port, named type.

So `list`, `dict`, `set`, `Mapping`, `Sequence`, `MappingProxyType`, `bytearray`, NumPy arrays and tensors are refused in records. An object that must hold them is a plain class in an edge file, with private fields only.

**Held by.** A custom lint rule. Neither compiler holds this. TypeScript lets a `readonly` object be given to a type whose field can change, which can then change it (ran). So the type with the changeable field must never exist.

```python
@dataclass(frozen=True)
class Room:
    people: list[Person]  # bad
    people: tuple[Person, ...]  # good
```

**Ways round.** *`object.__setattr__`:* mypy allows it on a frozen record, and `setattr` too (ran). Both names are refused in every file. *Changing an object whose type was inferred:* assigning to a field is refused except on `this` in an edge class and `.current` in `hooks/`. *Giving a list where a `readonly` array is asked, then changing the list:* closed in deciding code, as an array may be changed only by the function that made it, and not after it is handed on.

## 14. Effects

**Refuses.**

- Outside `hooks/`: any mention of `useEffect`, `useLayoutEffect`, `useInsertionEffect`, `useEffectEvent`, `useImperativeHandle` or `useSyncExternalStore`, however it was imported. Also a function given to `ref`.
- `import * as React` and the default import of React, in every file.
- Inside `hooks/`: passing on React's own names. An exported hook that takes a function with no inputs, or a list of things to watch. An effect whose function is itself an input, or only calls one. An effect that names nothing outside the page's own code.
- A second folder named `hooks`, and an import of a library that wraps effects. No outside library is on the views' list, so that needs no extra check.

**Held by.** A custom lint rule, by asking the type checker what each name is. It saw through `React.useEffect` (ran). Biome's `noRestrictedImports` with `importNames` caught `import { useEffect as run }`, but missed `React.useEffect` from both a namespace and a default import (ran).

```ts
export function useMount(run: () => void): void { useEffect(run, []); }        // bad
export function useKeyboardHeight(told: Told): void { /* listens to visualViewport */ } // good
```

**Ways round.** *A wrapper with a more specific name:* closed by looking at its inputs, not its name.

## 15. Comments

**Refuses.**

- Every comment in every code, style, page and config file. The one exception is `#!` on line 1 of a file that is run directly.
- A docstring that isn't on a public function, method, class or type, or has over 2 lines, or a line over 120 characters. Files, fields, constants, tests and fakes may not have one. In TypeScript a docstring is a `/** */` block right before the exported name.
- **A number with no reason.** Outside tests, any number other than 0, 1 and -1 must be the `value` of an entry in `tuned.toml`, which also needs a `reason`. The file that defines a named type may instead hold it in a record with `value` and `reason`.

A lint rule can't tell a tuned number from any other, so every number is treated as one. "Seconds in a minute" is an acceptable reason. In style sheets only 0, 1 and 100% may appear. Other values come from tokens in a generated file, made from entries that have a reason.

**Held by.** A custom lint rule: Python's `tokenize`, TypeScript's own scanner, and a parser for each config format. ruff has no rule that refuses all comments.

```python
limit = 40  # felt right on the phone      # bad

# good, in tuned.toml:
# [bubble_limit]
# value = 40
# reason = "Longest line that fits an iPhone SE, measured in June"
```

(The good example shows `#` only because it sits in a Python block. The file itself has none.)

**Ways round.** *A comment as text given to a name:* rule 7 refuses the unused name. *`int("40")`, `len("....")` or `20 + 20`:* sums and conversions of literals only are refused. *An empty reason, or one used twice:* refused, and a reason needs at least 3 words. *Tool instructions in comments, such as `/// <reference` or `# shellcheck`:* refused, and set in the tool's config instead. **Whether a docstring says what callers may rely on, and whether a reason is true, can't be decided by any lint rule.**

## 16. ADRs

**Refuses.** A file in `docs/adr/` with over 250 words, title and headings included. A word is an unbroken run of letters and digits, so `front-desk` is two. An apostrophe doesn't split a word.

**Held by.** A custom lint rule.

```
bad: 0007-credits.md, 251 words        good: 0007-credits.md, 250 words
```

**Ways round.** *Put the rest elsewhere:* the check holds a closed list of folders where documents may live. Pictures in `docs/adr/` are refused. *Split one decision over two records:* **a lint rule can't tell one decision from two.**

## 17. Unused text

**Refuses.** Any statement that is only a value: text, formatted text, bytes, a number, a name, a tuple or a comparison. Allowed statements are calls, `await`, `yield` and assignments. The docstrings of rule 15 are allowed, and so is `...` as the whole body of a port's method. TypeScript's `"use strict"` is refused, as modules are always strict.

**Held by.** A custom lint rule. ruff `B018` caught formatted text, bytes, a tuple and a number, but let plain text through, both at the top of a file and inside a function (ran). Biome `noUnusedExpressions` caught plain and template text (ran).

```python
def left(now: Session) -> Cents:
    "the lowest is checked elsewhere"  # bad
    return minus(now.held, now.lowest)  # good, on its own
```

**Ways round.** *`_ = "note"`:* assigning a literal to `_` or to an unused name is refused. *`str("note")`:* a call to a built-in or pure library function, standing alone as a statement, is refused, as it does nothing.

## 18. Silencers

**None, for anyone.** There is no exceptions file.

**Refuses.**

- In any file: `noqa`, `type: ignore`, `pyright:`, `pragma:`, `fmt: off`, `isort:`, `biome-ignore`, `@ts-ignore`, `@ts-expect-error`, `@ts-nocheck`, `eslint-disable`, `stylelint-disable`, `shellcheck disable`, `Stryker disable`, `v8 ignore` and `istanbul ignore`. Rule 15 already refuses the comments that hold them. The check's own list is built from pieces, so the check doesn't refuse itself.
- In code: `warnings.filterwarnings`, `contextlib.suppress`, an `except` or `catch` whose body does nothing, and `skip`, `skipif`, `xfail`, `only`, `todo` and `fails` on tests.
- In settings: each tool's config file must equal, key by key, the one the check expects. So a new `ignore`, `exclude`, `per-file-ignores`, `overrides` or `"off"` fails by itself. A config file for a tool the check doesn't know is refused.
- In the workflow: `continue-on-error`, `|| true` and `set +e`.

**Held by.** A custom lint rule.

```toml
[tool.ruff.lint.per-file-ignores]      # bad
"src/pay.py" = ["B018"]
# good: no such table, and src/pay.py is fixed
```

**Ways round.** *Changing the expected settings in the check:* possible, and plain to see in the change. The owner doesn't want protection against tampering.

## 19. Tests that notice

**Refuses.** A changed line of deciding code where a break goes unnoticed by every test.

**Deciding code here** is every code file except reach edges, `hooks/`, tests, fakes and generated files. So parse edges and views are included.

**A changed line** is one that `git diff --unified=0` marks as added or altered since the base commit. A moved line counts. If lines were only deleted, the next statement in that function counts. The base is where the branch left `main`. The answer depends on those two commits and nothing else.

**The breaks are a fixed list.** Every one that fits a changed line is tried, in order of file, line, column and list position. None is chosen by chance or by judgment.

| Break | Change |
| --- | --- |
| Condition | made always true, then always false |
| Comparison | edge moved (`<` to `<=`), then turned round |
| `and`, `or`, `not` | swapped, or removed |
| Arithmetic | `+` and `-` swapped, `*` and `/` swapped |
| Literal | number plus one, true and false swapped |
| Block | emptied |
| Statement | replaced by an error, so that every changed line has at least one break. `...` as a port method's whole body is not a statement, as it never runs |

Words shown to people get only the last break. Changing them would force tests to copy exact wording.

**Held by, for Python.** A custom mutation testing tool, which edits the syntax tree and runs the tests that reach the line. A small version ran in the lab. It made 15 breaks, found one real gap in the tests (`>` against `>=`), and gave the same result twice.

**Held by, for TypeScript.** Stryker with its Vitest runner, `mutate` given as line ranges, `coverageAnalysis: "perTest"` and `thresholds.break: 100`. It ran with Vitest 5 and exited 1 on an untested function. Its text break is off. Stryker makes no break at all for some lines, such as a plain `return x`. So each changed statement must also be run by a test, from Vitest's coverage. Coverage wasn't tried.

**Endless loops, without a clock.** The Python tool counts lines run in our own code, and stops at 10 times the normal count. That counts as noticed. The count was the same on both runs. Stryker does the same by counting hits, and reported "Hit limit reached (401/400)" (ran). Stryker also has a real-time limit. If one is ever reached, our mutation testing tool sees that the reason isn't the hit limit, and the check fails as "no answer", never as a pass.

**A break nobody could notice** fails like any other. The code must change so that the break matters. The list is short to keep these rare. No break is ever excused.

```python
# code: while left > now.lowest
# bad:  tests try 7 against 3 only. ">=" survives
# good: a test also tries 6 against 3
```

**Ways round.** *Move the line to an edge:* see rule 1. *A test with no real claim:* it notices nothing, so the breaks survive. *A test that copies the code's own sum:* breaks are noticed, but the answer may be wrong in both. **A lint rule can't tell whether a test expects the right thing.** *Flaky tests:* the unbroken code runs twice first, and must pass both times with the same line count.

## 20. The gate

**Refuses.** A push that breaks any rule, and a merge whose Tests are red. Everything runs where it runs today:

- **On the owner's Mac, before each push:** `scripts/check` runs every check here, mutation testing (rule 19) included. If one fails, the push is refused.
- **On the owner's Mac, before a pull request that changes the app is marked ready:** the Tests on the simulated iPhone.
- **On GitHub, once a pull request is marked ready:** every other Test. A draft runs none.
- **At merge:** `scripts/merge` refuses a draft or red Tests. It starts no new run.

The deploy has no step of its own. No paid plan and no GitHub runner on the Mac is needed.

**Held by.** Git's pre-push hook, `scripts/merge` and GitHub's Tests workflow. A custom lint rule also refuses a check that `scripts/check` doesn't call, and a check without a bad and a good example that it is run on.

```yaml
# bad: checks/copies.py exists, and scripts/check never calls it
# good: scripts/check calls it, and it has refused its bad example
```

---

## What no deterministic check can decide

1. Whether an `if` in an edge file is a rule of the product.
2. Whether a name, a docstring or a reason is true and useful.
3. Whether two pieces of code that look different do the same job.
4. Whether a guard, or a test's expected answer, is right.
5. Whether `None` stands for a hidden default.
6. Whether one decision was split over two records.
7. Whether all code that never runs has been found.

Known gaps the rules' own words leave open: helpers made public escape the 15 in rule 3, a constant argument escapes rule 6, and a function handed on as a value escapes the second half of rule 11.

## Strict readings to know about

These follow from "always the stricter reading", and each shapes the code:

- Every number except 0, 1 and -1 needs a written reason, not only tuned ones (rule 15).
- Named React props count towards the 3 inputs, though #1306 counted props as one (rule 4).
- Tests may not make named types directly, though #1306 let them (rule 9).
- If each caller of an input names one of a fixed set, such as `play(Sound.CHIME)`, it is refused even when callers differ. That is what rule 11 says word for word (rule 11).
- Shell scripts and plain JavaScript files are refused, so commands are written in Python.
- The 15 in rule 3 fits 94% of today's functions, by a rough count.
