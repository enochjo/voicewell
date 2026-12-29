import ast
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from mypy.nodes import TypeInfo

from lint.breach import Breach
from lint.constants import FEWEST_WORDS_THAT_TELL, settled, texts_in
from lint.origins import given_to
from lint.rules import is_test, stands_in
from lint.typed import FUNCTIONS, TypedFile, is_a_log_line
from lint.unions import is_a_record

_WENT_WRONG = "voicewell.shared.tasks.WentWrong"
_GOES_ELSEWHERE = (ast.Return, ast.Raise, ast.Continue, ast.Break)


@dataclass(frozen=True)
class _Ask:
    about: ast.expr
    if_so: bool


@dataclass(frozen=True)
class _Hiding:
    at: ast.expr | ast.stmt
    about: ast.expr
    then: str


def troubles_hidden(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file in files:
        is_held = file.path.parts[0] == "scripts" or not stands_in(file.path)
        for node in file.nodes if is_held and not is_test(file.path) else ():
            for hiding in _hidden(file, node):
                about = ast.unparse(hiding.about)
                says = (
                    f"{about} went wrong here, and {hiding.then}, so nobody hears of it. Hand it on as it is, raise, or tell whoever "
                    "must know"
                )
                yield Breach("failures", file.path, hiding.at.lineno, f"{file.module}: {about}", says)


def says_it_went_wrong(made: TypeInfo) -> bool:
    return any(base.fullname == _WENT_WRONG for base in made.mro)


def _hidden(file: TypedFile, node: ast.AST) -> Iterator[_Hiding]:
    match node:
        case ast.IfExp(test=test):
            for asked in _asks_whether_it_went_wrong(file, test):
                arm = node.body if asked.if_so else node.orelse
                if _is_filled_in(file, arm):
                    yield _Hiding(arm, asked.about, f"becomes {ast.unparse(arm)}")
        case ast.If(test=test):
            for asked in _asks_whether_it_went_wrong(file, test):
                if not _is_met_below(file, node, asked):
                    yield from _hiding_in(file, node, body=node.body if asked.if_so else node.orelse, about=asked.about)
        case ast.comprehension(ifs=tests):
            kept = [each for test in tests for each in _asks_whether_it_went_wrong(file, test) if not each.if_so]
            yield from (_Hiding(asked.about, asked.about, "is left out") for asked in kept)
        case ast.Assert(test=test):
            taken = _asks_whether_it_went_wrong(file, test)
            yield from (_Hiding(test, asked.about, "is taken to be impossible") for asked in taken)
        case ast.Match(subject=about, cases=cases):
            for case in cases:
                if any(map(says_it_went_wrong, _classes_met(file, case.pattern))):
                    yield from _hiding_in(file, node, body=case.body, about=about)
        case _:
            pass


def _is_met_below(file: TypedFile, choice: ast.If, asked: _Ask) -> bool:
    goes_elsewhere = isinstance(choice.body[-1], _GOES_ELSEWHERE)
    is_met = goes_elsewhere or _is_met_elsewhere(file, choice, asked.about) or _was_said_before(file, choice)
    return not (asked.if_so or choice.orelse) and is_met


def _was_said_before(file: TypedFile, choice: ast.If) -> bool:
    match choice.body:
        case [ast.Assign(targets=[ast.Name(id=name)])]:
            function = next((each for each in file.around(choice) if isinstance(each, FUNCTIONS)), file.tree)
            steps = [step for step in ast.walk(function) if step is not choice.body[0]]
            before = [value for step in steps for value in given_to(name, step)]
            return bool(before) and not any(_is_filled_in(file, value) for value in before)
        case _:
            return False


def _hiding_in(
    file: TypedFile, choice: ast.If | ast.Match, *, body: Sequence[ast.stmt], about: ast.expr
) -> Iterator[_Hiding]:
    if (then := _hides_it(file, choice, body)) is not None:
        yield _Hiding(choice if isinstance(choice, ast.If) else body[0], about, then)


def _asks_whether_it_went_wrong(file: TypedFile, test: ast.expr) -> Iterator[_Ask]:
    match test:
        case ast.Call(func=ast.Name(id="isinstance"), args=[about, kinds]):
            named = [made for part in ast.walk(kinds) if isinstance(part, ast.expr) for made in file.classes_said(part)]
            shown = about.target if isinstance(about, ast.NamedExpr) else about
            if any(map(says_it_went_wrong, named)):
                yield _Ask(shown, if_so=True)
            elif any(says_it_went_wrong(made) for made in file.classes_of(about) if made not in named):
                yield _Ask(shown, if_so=False)
        case ast.UnaryOp(op=ast.Not(), operand=inner):
            yield from (_Ask(each.about, not each.if_so) for each in _asks_whether_it_went_wrong(file, inner))
        case ast.BoolOp(values=values):
            yield from (each for value in values for each in _asks_whether_it_went_wrong(file, value))
        case _:
            pass


def _classes_met(file: TypedFile, pattern: ast.pattern) -> list[TypeInfo]:
    named = [node.cls for node in ast.walk(pattern) if isinstance(node, ast.MatchClass)]
    return [made for each in named for made in file.classes_said(each)]


def _is_met_elsewhere(file: TypedFile, choice: ast.If, about: ast.expr) -> bool:
    function = next((each for each in file.around(choice) if isinstance(each, FUNCTIONS)), file.tree)
    asked, here = (
        ast.unparse(about),
        set(ast.walk(choice.test)) | {inner for step in choice.body for inner in ast.walk(step)},
    )
    return any(
        isinstance(node, ast.Name | ast.Attribute)
        and isinstance(node.ctx, ast.Load)
        and node not in here
        and ast.unparse(node) == asked
        for node in ast.walk(function)
    )


def _hides_it(file: TypedFile, choice: ast.If | ast.Match, body: Sequence[ast.stmt]) -> str | None:
    does = [step for step in body if not is_a_log_line(file, step)]
    holders = list(file.around(choice))
    function = next((each for each in holders if isinstance(each, FUNCTIONS)), file.tree)
    gives_one_by_one = any(isinstance(node, ast.Yield) for node in ast.walk(function))
    match does:
        case [] | [ast.Pass()] if any(isinstance(each, ast.While) for each in holders):
            return None
        case []:
            return "nothing is done about it"
        case [ast.Pass() | ast.Continue()] if any(isinstance(each, ast.For | ast.AsyncFor) for each in holders):
            return "is passed over"
        case [ast.Pass()]:
            return "nothing is done about it"
        case [ast.Return(value=None)] if not gives_one_by_one:
            return "is let go"
        case [
            ast.Assign(value=given) | ast.AnnAssign(value=ast.expr() as given) | ast.Return(value=ast.expr() as given)
        ] if _is_filled_in(file, given):
            return f"becomes {ast.unparse(given)}"
        case _:
            return None


def _is_filled_in(file: TypedFile, given: ast.expr) -> bool:
    held = file.classes_of(given)
    is_a_record_of_ours = any(map(is_a_record, held))
    says_so = any(len(words.split()) >= FEWEST_WORDS_THAT_TELL for words in texts_in(given))
    return settled(file, given) and not is_a_record_of_ours and not says_so
