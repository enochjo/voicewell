import ast
import re
from collections.abc import Collection, Iterator, Mapping
from pathlib import PurePath

_FEWEST_WORDS = 4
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
_MAY_NOT_RUN = "claims: Every check here is in a loop or branch that may never run. Check outside it too"
_WAITS = "claims: This guesses how long something takes. Wait for the thing itself, or step the clock's fake"
_NOT_A_SENTENCE = "claims: This name doesn't say what is promised. Name the test as a short sentence"

_REAL_CLOCKS = frozenset({"asyncio", "time", "SystemClock()"})

type _Test = ast.FunctionDef | ast.AsyncFunctionDef


def hollow(tests: Mapping[PurePath, str], *, shown: Mapping[PurePath, str]) -> Iterator[str]:
    said = {run for path, body in shown.items() for words, _ in _sentences(path, body) for run in _runs(words)}
    for path, body in tests.items():
        for words, line in _sentences(path, body):
            if not said.isdisjoint(_runs(words)):
                yield f"{path}:{line}: {_SAME}"
        if path.suffix == ".py":
            yield from (f"{path}:{line}: {says}" for line, says in _hollow_in_python(ast.parse(body)))
        else:
            for named in _NAMED_IN_TYPESCRIPT.finditer(body):
                if len(named[2].split()) < _FEWEST_WORDS:
                    yield f"{path}:{_line(body, named.start())}: {_NOT_A_SENTENCE}"


def _sentences(path: PurePath, body: str) -> Iterator[tuple[str, int]]:
    for text, line in _texts(path, body):
        for part in () if _ASKS_THE_DATABASE.match(text) else _HOLE.split(text):
            yield part, line


def _runs(sentence: str) -> set[str]:
    words = [word.strip(_AROUND_A_WORD) for word in sentence.split()]
    return {" ".join(words[at : at + _FEWEST_WORDS]) for at in range(len(words) - _FEWEST_WORDS + 1)}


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
    for node in ast.walk(tree):
        match node:
            case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name):
                sure = _sure_names([each for each in ast.walk(node) if isinstance(each, ast.stmt)], sure_here)
                yield from ((line, _MAY_BE_EMPTY) for line in _pass_when_empty(node, sure))
                if name.startswith("test_"):
                    if len(name.split("_")) <= _FEWEST_WORDS:
                        yield node.lineno, _NOT_A_SENTENCE
                    if not _surely_checks(node.body, sure):
                        yield node.lineno, _MAY_NOT_RUN
            case ast.Attribute(value=clock, attr="sleep") if ast.unparse(clock) in real:
                yield node.lineno, _WAITS
            case ast.ImportFrom(module="asyncio" | "time", names=names) if any(each.name == "sleep" for each in names):
                yield node.lineno, _WAITS
            case _:
                pass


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
                case _:
                    pass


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
    return sure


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
            return isinstance(over, ast.Name) and over.id in sure


def _is_sure_to_give(call: ast.Call, sure: Collection[str]) -> bool:
    match call:
        case ast.Call(func=ast.Attribute(value=held, attr="items" | "values" | "keys"), args=[]):
            return _is_sure(held, sure)
        case ast.Call(func=ast.Name(id="range"), args=[ast.Constant(value=times)]):
            return bool(times)
        case ast.Call(func=ast.Name(id=name) | ast.Attribute(attr=name), args=args) if name in _GIVES_SURE:
            is_whole = name != "zip" or any(ast.unparse(each) == "strict=True" for each in call.keywords)
            return bool(args) and is_whole and all(_is_sure(each, sure) for each in args)
        case _:
            return False
