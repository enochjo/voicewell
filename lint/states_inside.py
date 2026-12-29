import ast
from collections.abc import Iterator, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass

from mypy.nodes import TypeInfo
from mypy.types import Instance, LiteralType, NoneType, Type, TypeType, get_proper_type

from lint.breach import Breach
from lint.machines import MOVES, Machine, machine_of, machines_in, states_of
from lint.origins import given_to
from lint.typed import FUNCTIONS, Function, TypedFile, functions_of, is_text, is_yes_or_no, values_given, values_in
from lint.unions import Classes, answer_of, fields_of, functions_in, is_a_record

_TOLD_WHEN = "datetime.datetime"
_ORDERS = (ast.Lt, ast.LtE, ast.Gt, ast.GtE)
_NO_REAL_TIME = frozenset({"datetime.datetime.min", "datetime.datetime.max", "datetime.date.min", "datetime.date.max"})


def states_declared_otherwise(classes: Classes) -> Iterator[Breach]:
    for machine in machines_in(classes):
        for file in classes.files:
            if machine.is_home_of(file.module):
                yield from _Home(classes, machine, file).breaches()


@dataclass(frozen=True, eq=False)
class _Home:
    classes: Classes
    machine: Machine
    file: TypedFile

    def breaches(self) -> Iterator[Breach]:
        yield from self._records()
        functions = [each for each in functions_of(self.file) if not isinstance(each, ast.Lambda)]
        for function in functions:
            yield from self._told_too_much(function)
            yield from self._only_asks_another(function)
            for test in _tests_in(function):
                yield from self._asked_otherwise(test)
        yield from self._answered_twice(functions)
        for node in self.file.nodes:
            if isinstance(node, ast.Attribute) and f"{self.file.full_name(node.value)}.{node.attr}" in _NO_REAL_TIME:
                says = f"{ast.unparse(node)} is a time that never was, kept to mean none. Name a state for that"
                yield self._breach("states", node.lineno, says=says)
            if isinstance(node, ast.Match):
                yield from self._matched_on_words(node)

    def _answered_twice(self, functions: Sequence[Function]) -> Iterator[Breach]:
        first = dict[frozenset[str], str]()
        for function in functions:
            apart = self._told_apart_by(function)
            if apart is not None and first.setdefault(apart, function.name) != function.name:
                says = f"{first[apart]} tells these apart already, and the two could come to disagree. Ask that"
                yield self._breach("states", function.lineno, says=says)

    def _records(self) -> Iterator[Breach]:
        for line, made in self.file.classes.items():
            if not (is_a_record(made) or made.is_newtype):
                says = f"{made.name} stands beside the moves of a {self.machine.called}, and could move one by itself. Leave only records and functions here"
                yield self._breach("machines", line, says=says)
            if made.fullname in self.machine.states | self.machine.events:
                yield from self._holds_more(line, made)
        for name in (self.machine.states | self.machine.events) if self.file.module == self.machine.home else ():
            if not self.machine.is_home_of(self.classes.ours[name].module_name):
                says = f"{name} is declared elsewhere. Declare each {self.machine.called}, and what may happen to it, beside its moves"
                yield self._breach("machines", 1, says=says)

    def _holds_more(self, line: int, made: TypeInfo) -> Iterator[Breach]:
        is_a_state = made.fullname in self.machine.states
        what = self.machine.called if is_a_state else f"what may happen to a {self.machine.called}"
        for name, held in fields_of(made).items():
            for whose, why in self._words_in(held, made.fullname, name=name, met=frozenset()):
                says = f"{whose} is {why}, so {made.name} is several kinds of {what}. Name a record for each"
                yield self._breach_of(whose, line, says=says)
            is_a_class = any(isinstance(one, TypeType) for one in values_in(held))
            if is_a_class or any(functions_in(held)) or self.classes.held_in(held) & states_of(self.classes):
                says = f"{name} of {made.name} says what follows, or could ask outside. Hold only what is true, or what happened"
                yield self._breach("machines", line, says=says)
        for name in _missing_in(made):
            says = f"{name} of {made.name} may be there or not, so {made.name} is several kinds of {what}. Name a record for each"
            yield self._breach_of(f"{made.fullname}: {name} may be missing", line, says=says)
        for name in _settled_beforehand(self.file, line):
            says = f"{name} of {made.name} is settled when nobody says it, so it can stand for never. Name a state that lacks it"
            yield self._breach_of(f"{made.fullname}: {name} is settled", line, says=says)

    def _words_in(self, held: Type, whose: str, *, name: str, met: AbstractSet[str]) -> Iterator[tuple[str, str]]:
        words = [value for value in values_in(held) if isinstance(value, LiteralType)]
        if is_yes_or_no(held):
            yield f"{whose}.{name}", "a yes or no"
        elif len(words) > 1 or any(map(_is_a_member, values_in(held))):
            yield f"{whose}.{name}", "one of several words"
        for inner in sorted(self.classes.held_in(held) - met):
            made = self.classes.ours[inner]
            for field, kept in fields_of(made).items() if is_a_record(made) else ():
                yield from self._words_in(kept, made.fullname, name=field, met=met | {inner})

    def _told_too_much(self, function: Function) -> Iterator[Breach]:
        signature = self.file.signature(function)
        if signature is None or not self.classes.held_in(answer_of(signature)) & self.machine.states:
            return
        if self.classes.one_of(answer_of(signature)) != self.classes.held_in(answer_of(signature)):
            says = f"This hides a {self.machine.called} in something else. Give it alone"
            yield self._breach("machines", function.lineno, says=says)
        states = [held for held in signature.arg_types if self.classes.held_in(held) & self.machine.states]
        for held in signature.arg_types:
            is_told = held in states[:1] or bool(self.classes.one_of(held) & self.machine.events) or _is_when(held)
            tells_all = function.name == MOVES or bool(states) or _picks(held)
            if tells_all and not is_told:
                says = (
                    f"{function.name} is told {get_proper_type(held)} beside what happened, so whoever asks picks what follows. Tell it only "
                    f"the {self.machine.called}, what happened and when, and put anything else in what happened"
                )
                yield self._breach("machines", function.lineno, says=says)

    def _only_asks_another(self, function: Function) -> Iterator[Breach]:
        match function.body:
            case [ast.Return(value=(ast.UnaryOp(operand=ast.Call() as asked) | (ast.Call() as asked)))]:
                given = {each.arg for each in function.args.args}
                hands_on_all = given.issuperset(ast.unparse(each) for each in values_given(asked))
                if hands_on_all and is_yes_or_no(self.file.type_of(asked)):
                    says = f"{ast.unparse(asked.func)} answers this already. Ask that, so that there is one answer to change"
                    yield self._breach("states", function.lineno, says=says)
            case _:
                pass

    def _told_apart_by(self, function: Function) -> frozenset[str] | None:
        match function.body:
            case [ast.Match(cases=cases)]:
                yes, no = self._answered(cases, says_so=True), self._answered(cases, says_so=False)
                return None if yes is None or no is None else min(yes, no, key=sorted)
            case _:
                return None

    def _answered(self, cases: Sequence[ast.match_case], *, says_so: bool) -> frozenset[str] | None:
        found = set[str]()
        for case in cases:
            match case.body:
                case [ast.Return(value=ast.Constant(value=bool(said)))] if case.guard is None:
                    kinds = [each for each in ast.walk(case.pattern) if isinstance(each, ast.MatchClass)]
                    named = {made.fullname for each in kinds for made in self.file.classes_said(each.cls)}
                    found |= named if said is says_so else set()
                case _:
                    return None
        return frozenset(found)

    def _matched_on_words(self, match: ast.Match) -> Iterator[Breach]:
        named = [each for case in match.cases for each in ast.walk(case.pattern) if isinstance(each, ast.MatchValue)]
        words = [each for each in named if isinstance(each.value, ast.Constant)]
        if words:
            says = f"{ast.unparse(match.subject)} is told apart by what is written in it. Name a record for each"
            yield self._breach_of(f"{self.file.module}: {ast.unparse(match.subject)}", match.lineno, says=says)

    def _asked_otherwise(self, test: ast.expr) -> Iterator[Breach]:
        why = self._why_not(test)
        if why is not None:
            says = f"{ast.unparse(test)} {why}. Name a record for each case, or compare what is held with what happened"
            yield self._breach_of(f"{self.file.module}: {ast.unparse(test)}", test.lineno, says=says)

    def _why_not(self, test: ast.expr) -> str | None:
        match test:
            case ast.Compare(left=one, ops=[op], comparators=[other]):
                return self._why_not_compared(one, op, other=other)
            case ast.Call():
                asked = self.file.asked(test.func)
                is_ours = asked.startswith("voicewell.") or asked.endswith(".isdisjoint")
                return (
                    None
                    if is_ours or asked in {"isinstance", "builtins.isinstance"}
                    else "decides by something that no type names"
                )
            case ast.Name(id=name):
                set_to = self._set_to(test, name)
                return (
                    None if set_to and is_yes_or_no(self.file.type_of(test)) else "turns on whether something is there"
                )
            case ast.Constant(value=bool()):
                return None
            case ast.Attribute():
                return "turns on a yes or no that is held"
            case _:
                return "decides in a way that no check can follow"

    def _why_not_compared(self, one: ast.expr, op: ast.cmpop, *, other: ast.expr) -> str | None:
        if isinstance(op, ast.Is | ast.IsNot):
            return self._why_not_found(one, other=other)
        looks_inside = any(is_text(self.file.type_of(side)) for side in (one, other))
        if looks_inside and not isinstance(op, ast.Eq | ast.NotEq):
            return "looks inside a text"
        if isinstance(other, ast.Constant) and not isinstance(op, _ORDERS):
            return "holds it against a word or number made up here"
        told = [self._told_by(side) for side in (one, other)]
        is_known = any(told) and False not in told
        return "is known from the state alone, so it is a state of its own" if is_known else None

    def _why_not_found(self, one: ast.expr, *, other: ast.expr) -> str | None:
        if isinstance(other, ast.Constant) and self._is_from_the_state(one) and not _is_used_beside(self.file, one):
            return "turns on whether something is there"
        is_found = isinstance(one, ast.Name | ast.Attribute | ast.NamedExpr) or self._why_not(one) is None
        return None if is_found else "decides by something that no type names"

    def _told_by(self, side: ast.expr) -> bool | None:
        names = [node for node in ast.walk(side) if isinstance(node, ast.Name)]
        if not names:
            return None
        return all(self._is_from_the_state(node) for node in names if not node.id.lstrip("_").isupper())

    def _is_from_the_state(self, node: ast.expr) -> bool:
        if isinstance(node, ast.Attribute):
            return machine_of(self.classes, self.file.type_of(node.value)) is self.machine
        if not isinstance(node, ast.Name):
            return False
        if (held := self.file.type_of(node)) is not None and self.classes.one_of(held) & self.machine.states:
            return True
        for case in (each for each in self.file.around(node) if isinstance(each, ast.match_case)):
            for pattern in (each for each in ast.walk(case.pattern) if isinstance(each, ast.MatchClass)):
                caught = {each.name for each in ast.walk(pattern) if isinstance(each, ast.MatchAs)}
                if node.id in caught:
                    return bool({made.fullname for made in self.file.classes_said(pattern.cls)} & self.machine.states)
        set_to = self._set_to(node, node.id)
        return bool(set_to) and all(self._told_by(value) is True for value in set_to)

    def _set_to(self, used: ast.expr, name: str) -> Sequence[ast.expr]:
        within = next((each for each in self.file.around(used) if isinstance(each, FUNCTIONS)), None)
        return [] if within is None else [value for node in ast.walk(within) for value in given_to(name, node)]

    def _breach(self, rule: str, line: int, *, says: str) -> Breach:
        return self.machine.breach(rule, self.file, line, says=says)

    def _breach_of(self, about: str, line: int, *, says: str) -> Breach:
        return Breach("states", self.file.path, line, about, says)


def _is_when(held: Type) -> bool:
    return all(isinstance(one, Instance) and one.type.fullname == _TOLD_WHEN for one in values_in(held))


def _picks(held: Type) -> bool:
    words = [one for one in values_in(held) if isinstance(one, LiteralType)]
    is_anything = isinstance(held, Instance) and held.type.fullname == "builtins.object"
    return (
        is_anything
        or len(words) > 1
        or is_yes_or_no(held)
        or any(functions_in(held))
        or any(map(_is_a_member, values_in(held)))
    )


def _is_a_member(held: Type) -> bool:
    return isinstance(held, Instance) and held.type.is_enum


def _is_used_beside(file: TypedFile, asked: ast.expr) -> bool:
    name = ast.unparse(asked)
    either = [each for each in file.around(asked) if isinstance(each, ast.BoolOp | ast.IfExp)]
    return any(ast.unparse(node) == name for each in either for node in ast.walk(each) if node is not asked)


def _missing_in(made: TypeInfo) -> list[str]:
    return [name for name, held in fields_of(made).items() if any(isinstance(one, NoneType) for one in values_in(held))]


def _settled_beforehand(file: TypedFile, line: int) -> Iterator[str]:
    declared = next((node for node in file.nodes if isinstance(node, ast.ClassDef) and node.lineno == line), None)
    for step in () if declared is None else declared.body:
        match step:
            case ast.AnnAssign(target=ast.Name(id=name), value=ast.expr() as value) if ast.unparse(value) != "None":
                yield name
            case _:
                pass


def _tests_in(function: Function) -> Iterator[ast.expr]:
    signature_says_yes = function.returns is not None and ast.unparse(function.returns) == "bool"
    for node in ast.walk(function):
        match node:
            case ast.If(test=test) | ast.IfExp(test=test) | ast.While(test=test) | ast.Assert(test=test):
                yield from _each_in(test)
            case ast.match_case(guard=ast.expr() as test):
                yield from _each_in(test)
            case ast.comprehension(ifs=tests):
                yield from (each for test in tests for each in _each_in(test))
            case ast.Return(value=ast.expr() as test) if signature_says_yes and not isinstance(test, ast.IfExp):
                yield from _each_in(test)
            case ast.Assign(value=ast.Compare() | ast.BoolOp() | ast.UnaryOp(op=ast.Not()) as test):
                yield from _each_in(test)
            case _:
                pass


def _each_in(test: ast.expr) -> Iterator[ast.expr]:
    match test:
        case ast.BoolOp(values=values):
            yield from (each for value in values for each in _each_in(value))
        case ast.UnaryOp(op=ast.Not(), operand=inner):
            yield from _each_in(inner)
        case _:
            yield test
