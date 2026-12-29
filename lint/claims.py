import ast
import re
from collections.abc import Collection, Iterator, Mapping
from pathlib import PurePath

_FEWEST_WORDS = 4
_FEWEST_CHECKED = 3
_FEWEST_OF_THE_PAGES = 3
_FEWEST_THAT_SAY = 3
_SAYS_NOTHING = frozenset(
    {
        *("a", "all", "an", "and", "are", "as", "basic", "be", "behaves", "can"),
        *("case", "correct", "correctly", "do", "does", "every", "everything", "expected", "fine", "for"),
        *("good", "handles", "in", "is", "it", "its", "of", "ok", "okay", "on"),
        *("properly", "right", "should", "simple", "something", "stuff", "successfully", "test", "tests", "that"),
        *("the", "thing", "things", "this", "to", "we", "well", "when", "will", "with"),
        *("work", "working", "works"),
    }
)
_GIVES_SURE = frozenset({"zip", "enumerate", "sorted", "reversed", "list", "tuple", "set", "product"})
_SAID_IN_TYPESCRIPT = re.compile(r"\"((?:\\.|[^\"\\\n])*)\"|`((?:\\.|[^`\\])*)`")
_WRITTEN_BETWEEN_TAGS = re.compile(r">([^<>{}]+)<")
_AROUND_A_WORD = ".,:;!?\"'“”()"
_HOLE = re.compile(r"\$\{[^}]*\}")
_ASKS_THE_DATABASE = re.compile(r"(?:SELECT|INSERT|UPDATE|DELETE|CREATE)\b")
_TITLE = re.compile(r"(?<=\()\s*\"(?:\\.|[^\"\\\n])*\"(?=, (?:async )?\(.*\) => \{)")
_NAMED_IN_TYPESCRIPT = re.compile(r"\b(?:test|it)(?:\.\w+)*(?:\([^()\n]*\))?\(\s*([\"`])((?:\\.|(?!\1).)*)\1")
_SAME = "claims: This checks the app's own words, so a better word breaks it. Check what they tell, or make words up"
_MAY_BE_EMPTY = "claims: This passes when there is nothing to check. Compare the whole list with the one expected"
_MAY_NOT_RUN = (
    "claims: This check may never run. Compare the whole list with the one expected, outside any loop or branch"
)
_CHECKS_NOTHING = (
    "claims: Nothing here is sure to be checked. Claim what a person would see, outside any loop or branch"
)
_WAITS = "claims: This guesses how long something takes. Wait for the thing itself, or step the clock's fake"
_WORKED_OUT = "claims: This works its answer out, as the code does. Write the answer by hand"
_NOT_A_SENTENCE = "claims: This name doesn't say what is promised. Name the test as a short sentence"

_REAL_CLOCKS = frozenset({"asyncio", "time", "SystemClock()"})

type _Test = ast.FunctionDef | ast.AsyncFunctionDef


def hollow(tests: Mapping[PurePath, str], *, shown: Mapping[PurePath, str]) -> Iterator[str]:
    said = _runs_said(shown, _FEWEST_WORDS)
    said_by_the_page = _runs_said(shown, _FEWEST_OF_THE_PAGES)
    said_shortly = {run for run in _runs_said(shown, _FEWEST_CHECKED) if _is_all_words(run)}
    for path, body in tests.items():
        in_python = path.suffix == ".py"
        known, fewest = (said, _FEWEST_WORDS) if in_python else (said_by_the_page, _FEWEST_OF_THE_PAGES)
        lines = {line for words, line in _sentences(path, body) if not known.isdisjoint(_runs(words, fewest))}
        if in_python:
            checked = _checked(ast.parse(body))
            lines |= {line for words, line in checked if not said_shortly.isdisjoint(_runs(words, _FEWEST_CHECKED))}
            yield from (f"{path}:{line}: {says}" for line, says in _hollow_in_python(ast.parse(body)))
        else:
            for named in _NAMED_IN_TYPESCRIPT.finditer(body):
                if not _promises(named[2]):
                    yield f"{path}:{_line(body, named.start())}: {_NOT_A_SENTENCE}"
        yield from (f"{path}:{line}: {_SAME}" for line in sorted(lines))


def _promises(name: str) -> bool:
    words = [word.strip(_AROUND_A_WORD).lower() for word in name.split()]
    return len(words) >= _FEWEST_WORDS and sum(word not in _SAYS_NOTHING for word in words) >= _FEWEST_THAT_SAY


def _runs_said(shown: Mapping[PurePath, str], fewest: int) -> set[str]:
    return {run for path, body in shown.items() for words, _ in _sentences(path, body) for run in _runs(words, fewest)}


def _sentences(path: PurePath, body: str) -> Iterator[tuple[str, int]]:
    for text, line in _texts(path, body):
        for part in () if _ASKS_THE_DATABASE.match(text) else _HOLE.split(text):
            yield part, line


def _runs(sentence: str, length: int) -> set[str]:
    words = [word.strip(_AROUND_A_WORD) for word in sentence.split()]
    return {" ".join(words[at : at + length]) for at in range(len(words) - length + 1)}


def _is_all_words(run: str) -> bool:
    return all(any(map(str.isalpha, word)) for word in run.split())


def _checked(tree: ast.Module) -> Iterator[tuple[str, int]]:
    for claim in (node.test for node in ast.walk(tree) if isinstance(node, ast.Assert)):
        for node in ast.walk(claim):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                yield node.value, node.lineno


def _texts(path: PurePath, body: str) -> Iterator[tuple[str, int]]:
    if path.suffix != ".py":
        for found in _SAID_IN_TYPESCRIPT.finditer(_TITLE.sub(_blank, body)):
            yield next(filter(None, found.groups()), ""), _line(body, found.start())
        for found in _WRITTEN_BETWEEN_TAGS.finditer(body if path.suffix == ".tsx" else ""):
            yield found[1], _line(body, found.start())
        return
    for node in ast.walk(ast.parse(body)):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value, node.lineno


def _blank(title: re.Match[str]) -> str:
    return re.sub(r"[^\n]", " ", title[0])


def _line(body: str, at: int) -> int:
    return body.count("\n", 0, at) + 1


def _hollow_in_python(tree: ast.Module) -> Iterator[tuple[int, str]]:
    sure_here, real = _sure_names(tree.body, set()), {*_REAL_CLOCKS, *_names_of_real_clocks(tree)}
    yield from ((line, _WAITS) for line in _waits_for_real(tree, real))
    for node in ast.walk(tree):
        match node:
            case ast.FunctionDef() | ast.AsyncFunctionDef():
                yield from _hollow_in_a_function(node, sure_here)
            case ast.Assert(test=ast.Compare(ops=[ast.Eq()], left=one, comparators=[other])) if any(
                map(_is_worked_out, (one, other))
            ):
                yield node.lineno, _WORKED_OUT
            case _:
                pass


def _waits_for_real(tree: ast.Module, real: Collection[str]) -> Iterator[int]:
    for node in ast.walk(tree):
        match node:
            case ast.Attribute(value=clock, attr="sleep") if ast.unparse(clock) in real:
                yield node.lineno
            case ast.Call(func=ast.Attribute(value=ast.Name(id="asyncio"), attr="wait"), keywords=named) if any(
                each.arg == "timeout" for each in named
            ):
                yield node.lineno
            case (
                ast.ExceptHandler(type=ast.Name(id="TimeoutError"))
                | ast.Call(func=ast.Attribute(attr="raises"), args=[ast.Name(id="TimeoutError"), *_])
            ):
                yield node.lineno
            case ast.Import(names=[ast.alias(name="threading")]) | ast.ImportFrom(module="threading"):
                yield node.lineno
            case ast.ImportFrom(module="asyncio" | "time", names=names) if any(each.name == "sleep" for each in names):
                yield node.lineno
            case _:
                pass


def _hollow_in_a_function(function: _Test, sure_here: Collection[str]) -> Iterator[tuple[int, str]]:
    sure = _sure_names([each for each in ast.walk(function) if isinstance(each, ast.stmt)], sure_here)
    yield from ((line, _MAY_BE_EMPTY) for line in _pass_when_empty(function, sure))
    if function.name.startswith("test_"):
        if not _promises(" ".join(function.name.split("_")[1:])):
            yield function.lineno, _NOT_A_SENTENCE
        may_never_run = list(_may_never_run(function.body, sure))
        yield from ((line, _MAY_NOT_RUN) for line in may_never_run)
        if not may_never_run and not _surely_checks(function.body, sure):
            yield function.lineno, _CHECKS_NOTHING


def _is_worked_out(answer: ast.expr) -> bool:
    match answer:
        case ast.BinOp(left=ast.List() | ast.Tuple(), op=ast.Mult()) | ast.BinOp(op=ast.BitOr() | ast.BitAnd()):
            return False
        case ast.BinOp():
            return any(isinstance(each, ast.Name) for each in ast.walk(answer))
        case _:
            return False


def _names_of_real_clocks(tree: ast.Module) -> Iterator[str]:
    for node in ast.walk(tree):
        match node:
            case ast.Import(names=names):
                yield from (each.asname or each.name for each in names if each.name in _REAL_CLOCKS)
            case ast.Assign(targets=[named], value=value) if ast.unparse(value) in _REAL_CLOCKS:
                yield ast.unparse(named)
            case _:
                pass


def _pass_when_empty(test: _Test, sure: Collection[str]) -> Iterator[int]:
    for claim in (node.test for node in ast.walk(test) if isinstance(node, ast.Assert)):
        denied = {id(node.operand) for node in ast.walk(claim) if isinstance(node, ast.UnaryOp)}
        for node in ast.walk(claim):
            match node:
                case ast.Call(func=ast.Name(id="all" | "any" as asks), args=[each]) if asks == "all" or (
                    id(node) in denied
                ):
                    if not _is_sure(each, sure):
                        yield node.lineno
                case (
                    ast.UnaryOp(op=ast.Not(), operand=ast.ListComp() | ast.SetComp() | ast.DictComp() as every)
                    | ast.Compare(
                        left=ast.ListComp() | ast.SetComp() | ast.DictComp() as every,
                        ops=[ast.Eq()],
                        comparators=[ast.List(elts=[]) | ast.Dict(keys=[]) | ast.Call(args=[])],
                    )
                    | ast.Compare(left=every, ops=[ast.LtE()], comparators=[ast.Set()])
                    | ast.Compare(left=ast.Set(), ops=[ast.GtE()], comparators=[every])
                ) if not any(_is_sure(each, sure) for each in _drawn_from(every)):
                    yield node.lineno
                case _:
                    pass


def _may_never_run(body: Collection[ast.stmt], sure: Collection[str]) -> Iterator[int]:
    for step in body:
        match step:
            case ast.If(body=one, orelse=other):
                yield from (claim.lineno for claim in _claims_in(one) if not other)
                yield from _may_never_run([*one, *other], sure)
            case ast.For(iter=over, body=inner) | ast.AsyncFor(iter=over, body=inner) if not _is_sure(over, sure):
                yield from (claim.lineno for claim in _claims_in(inner))
            case (
                ast.For(body=inner)
                | ast.AsyncFor(body=inner)
                | ast.With(body=inner)
                | ast.AsyncWith(body=inner)
                | ast.Try(body=inner)
            ):
                yield from _may_never_run(inner, sure)
            case _:
                pass


def _claims_in(body: Collection[ast.stmt]) -> list[ast.Assert]:
    return [node for step in body for node in ast.walk(step) if isinstance(node, ast.Assert)]


def _drawn_from(every: ast.expr) -> list[ast.expr]:
    return [each.iter for each in getattr(every, "generators", [])] or [every]


def _surely_checks(body: Collection[ast.stmt], sure: Collection[str]) -> bool:
    return any(_checks(each, sure) for each in body)


def _checks(step: ast.stmt, sure: Collection[str]) -> bool:
    match step:
        case ast.With(items=items, body=body) | ast.AsyncWith(items=items, body=body):
            raises = any(ast.unparse(item.context_expr).startswith("pytest.raises") for item in items)
            return raises or _surely_checks(body, sure)
        case ast.For(iter=over, body=body) | ast.AsyncFor(iter=over, body=body):
            return _is_sure(over, sure) and _surely_checks(body, sure)
        case ast.If(body=body, orelse=orelse):
            return _surely_checks(body, sure) and _surely_checks(orelse, sure)
        case ast.Try(body=body, finalbody=last):
            return _surely_checks([*body, *last], sure)
        case _:
            return isinstance(step, ast.Assert)


def _sure_names(body: Collection[ast.stmt], known: Collection[str]) -> set[str]:
    sure = set(known)
    for step in sorted(body, key=lambda each: each.lineno):
        targets = step.targets if isinstance(step, ast.Assign) else []
        targets += [step.target] if isinstance(step, ast.AnnAssign) else []
        if isinstance(step, ast.Assign | ast.AnnAssign) and step.value is not None:
            named = {ast.unparse(each) for each in targets}
            sure = sure | named if _is_sure(step.value, sure) else sure - named
        if isinstance(step, ast.Assert) and (name := _claimed_to_hold_some(step.test, sure)) is not None:
            sure |= {name}
    return sure


def _claimed_to_hold_some(claim: ast.expr, sure: Collection[str]) -> str | None:
    match claim:
        case ast.Compare(
            left=ast.Call(func=ast.Name(id="len"), args=[ast.Name(id=name)]),
            ops=[ast.Gt() | ast.Eq()],
            comparators=[ast.Constant(value=int() as fewest)],
        ):
            return name if fewest > 0 or isinstance(claim.ops[0], ast.Gt) else None
        case ast.Compare(
            left=ast.Name(id=name) | ast.ListComp(generators=[ast.comprehension(iter=ast.Name(id=name), ifs=[])]),
            ops=[ast.Eq()],
            comparators=[expected],
        ):
            return name if _is_sure(expected, sure) else None
        case _:
            return None


def _is_sure(over: ast.expr, sure: Collection[str]) -> bool:
    match over:
        case ast.List(elts=held) | ast.Tuple(elts=held) | ast.Set(elts=held):
            return any(not isinstance(each, ast.Starred) or _is_sure(each.value, sure) for each in held)
        case ast.Dict(keys=keys, values=values):
            pairs = zip(keys, values, strict=True)
            return any(key is not None or _is_sure(value, sure) for key, value in pairs)
        case ast.ListComp() | ast.SetComp() | ast.DictComp() | ast.GeneratorExp():
            return all(not each.ifs and _is_sure(each.iter, sure) for each in over.generators)
        case ast.Call():
            return _is_sure_to_give(over, sure)
        case _:
            begun = over.value if isinstance(over, ast.Subscript) and _takes_the_first(over.slice) else over
            return isinstance(begun, ast.Name) and begun.id in sure


def _takes_the_first(some: ast.expr) -> bool:
    match some:
        case ast.Slice(lower=None, upper=ast.Constant(value=int() as most)):
            return most > 0
        case _:
            return False


def _is_sure_to_give(call: ast.Call, sure: Collection[str]) -> bool:
    match call:
        case ast.Call(func=ast.Attribute(value=held, attr="items" | "values" | "keys"), args=[]):
            return _is_sure(held, sure)
        case ast.Call(func=ast.Name(id="range"), args=args):
            numbers = [each.value for each in args if isinstance(each, ast.Constant) and isinstance(each.value, int)]
            return len(numbers) == len(args) and len(range(*numbers)) > 0
        case ast.Call(func=ast.Name(id=name) | ast.Attribute(attr=name), args=args) if name in _GIVES_SURE:
            if name == "zip":
                return "strict=True" in map(ast.unparse, call.keywords) and any(_is_sure(each, sure) for each in args)
            return bool(args) and all(_is_sure(each, sure) for each in args)
        case _:
            return False
