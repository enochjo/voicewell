import ast
import re
from collections.abc import Iterator, Sequence
from collections.abc import Set as AbstractSet

from mypy.types import Instance, Type

from lint.breach import Breach
from lint.reached import imported_into
from lint.rules import is_test, stands_in
from lint.typed import FUNCTIONS, TypedFile, is_a_constant, values_in

_LANGUAGES = "voicewell.shared.languages"
_FEWEST_LETTERS_OF_A_LANGUAGE = 3
_MONEY = "voicewell.shared.money"
_IS_MONEY = re.compile(r"(?:^|_)(?:cents|credits|dollars|price|usd)(?:_|$)", re.IGNORECASE)
_A_SUM = re.compile(r"\$\d")
_STRIPE = "voicewell.front_desk.credits.stripe.adapter"
_MOVES_NO_MONEY = frozenset({"/checkout/sessions"})
_SAYS_IT_IS_THE_SAME_ASK = "Idempotency-Key"
_CENTS_IN_A_DOLLAR = "100"
_ROUNDS = frozenset({"quantize"})
_LASTS = re.compile(
    r"(?:^|_)(?:after|age|cooldown|delay|every|for|grace|interval|period|timeout|ttl|until|wait|waits|within)$",
    re.IGNORECASE,
)
_SOCKET = "WebSocket"
_MAY_FIND_IT_GONE = re.compile(r"^(?:close|(?:send|receive)_(?:text|bytes|json))$")
_UNTIL_IT_CLOSES = "_until_it_closes()"


def facts_of_shared(files: Sequence[TypedFile]) -> Iterator[Breach]:
    languages = _names_of_languages(files)
    for file in (each for each in files if not is_test(each.path)):
        for node in file.nodes:
            yield from _length_without_a_unit(file, node)
            yield from _part_of_a_length(file, node)
            yield from _socket_that_may_be_gone(file, node)
            yield from _paid_without_a_key(file, node) if file.module == _STRIPE else ()
            if not stands_in(file.path):
                yield from _language_named(file, node, languages)
                yield from _money_reckoned(file, node) if file.module != _MONEY else ()


def _names_of_languages(files: Sequence[TypedFile]) -> AbstractSet[str]:
    said = [node for file in files if file.module == _LANGUAGES for node in file.nodes if isinstance(node, ast.Call)]
    given = [each for call in said for each in (*call.args, *(named.value for named in call.keywords))]
    named = [each.value for each in given if isinstance(each, ast.Constant) and isinstance(each.value, str)]
    return {name for name in named if len(name) >= _FEWEST_LETTERS_OF_A_LANGUAGE and name[0].isalpha()}


def _language_named(file: TypedFile, node: ast.AST, languages: AbstractSet[str]) -> Iterator[Breach]:
    match node:
        case ast.Constant(value=str(name)) if name in languages and file.module != _LANGUAGES:
            says = (
                f"Only shared/languages.py names a language, and this names {name}. Pass its code in, or add the fact this needs to "
                "its entry there"
            )
            yield Breach("languages", file.path, node.lineno, f"{file.module}: {name}", says)
        case _:
            pass


def _money_reckoned(file: TypedFile, node: ast.AST) -> Iterator[Breach]:
    says = None
    match node:
        case ast.BinOp(left=one, op=ast.Mult() | ast.Div() | ast.FloorDiv() | ast.Mod(), right=other) if (
            _CENTS_IN_A_DOLLAR in {ast.unparse(one), ast.unparse(other)} and _is_about_money(file, node)
        ):
            says = f"{ast.unparse(node)} turns dollars into cents or back"
        case ast.Constant(value=float()) if any(name.startswith(_MONEY) for name, _ in imported_into(file).values()):
            says = f"{ast.unparse(node)} is a float, which can't hold every sum of cents"
        case ast.Call(func=ast.Name(id="round"), args=[held, *_]) if "decimal.Decimal" in _kinds_of(file.type_of(held)):
            says = f"{ast.unparse(node)} rounds money"
        case ast.Constant(value=str(text)) if text == "$" or _A_SUM.match(text):
            says = "This reads or writes a sum in dollars"
        case ast.Call(func=ast.Attribute(attr=rounds)) if rounds in _ROUNDS:
            says = f"{ast.unparse(node)} rounds money"
        case ast.Name(id=name, ctx=ast.Store()) if _IS_MONEY.search(name) and _is_a_float(file.type_of(node)):
            says = f"{name} is a float, which can't hold every sum of cents"
        case ast.arg(arg=name, annotation=ast.Name(id="float")) if _IS_MONEY.search(name):
            says = f"{name} is a float, which can't hold every sum of cents"
        case _:
            pass
    if says is not None:
        mend = "Only shared/money.py reckons, rounds and writes money, so that every sum agrees. Ask it"
        yield Breach("facts", file.path, getattr(node, "lineno", 1), f"{file.module}: {says}", f"{says}. {mend}")


def _paid_without_a_key(file: TypedFile, node: ast.AST) -> Iterator[Breach]:
    match node:
        case ast.Call(func=ast.Attribute(value=asked, attr="post"), args=[ast.Constant(value=path), *_]) if (
            path in _MOVES_NO_MONEY or _SAYS_IT_IS_THE_SAME_ASK in ast.unparse(asked)
        ):
            pass
        case ast.Call(func=ast.Attribute(attr="post")):
            says = (
                "Asked again after a lost answer, this moves the money twice. Send the key that is kept with it: "
                f"self._stripe.saying({{'{_SAYS_IT_IS_THE_SAME_ASK}': key}}).post(…)"
            )
            yield Breach("facts", file.path, node.lineno, f"{file.module}: post", says)
        case _:
            pass


def _is_about_money(file: TypedFile, sum_: ast.BinOp) -> bool:
    holder = file.holders.get(sum_)
    named = [ast.unparse(target) for target in holder.targets] if isinstance(holder, ast.Assign) else []
    named += [node.id for node in ast.walk(sum_) if isinstance(node, ast.Name)]
    named += [node.attr for node in ast.walk(sum_) if isinstance(node, ast.Attribute)]
    return any(map(_IS_MONEY.search, named))


def _is_a_float(held: Type | None) -> bool:
    return "builtins.float" in _kinds_of(held)


def _kinds_of(held: Type | None) -> set[str]:
    return set() if held is None else {value.type.fullname for value in values_in(held) if isinstance(value, Instance)}


def _length_without_a_unit(file: TypedFile, node: ast.AST) -> Iterator[Breach]:
    match node:
        case ast.Name(id=name, ctx=ast.Store()) if _is_a_length_of_time(name):
            kinds = _kinds_of(file.type_of(node))
        case ast.arg(arg=name, annotation=ast.expr()) if _is_a_length_of_time(name):
            kinds = _kinds_of(_type_of_input(file, node))
        case ast.Call(func=ast.Name(id="timedelta"), keywords=[ast.keyword(arg=unit, value=ast.Name(id=name))]) if (
            is_a_constant(name) and not name.lower().endswith(str(unit))
        ):
            kinds = {"builtins.int"}
        case _:
            return
    if kinds & {"builtins.float", "builtins.int"}:
        says = f"{name} doesn't say its unit. Make it a timedelta, or end its name in _seconds"
        yield Breach("units", file.path, node.lineno, f"{file.module}: {name}", says)


def _part_of_a_length(file: TypedFile, node: ast.AST) -> Iterator[Breach]:
    match node:
        case ast.Attribute(value=length, attr="seconds" | "microseconds" as part) if any(
            made.fullname == "datetime.timedelta" for made in file.classes_of(length)
        ):
            says = f"{ast.unparse(node)} leaves out the days, so a day and a second is one second. Ask for .total_seconds()"
            yield Breach("units", file.path, node.lineno, f"{file.module}: {ast.unparse(length)}.{part}", says)
        case _:
            pass


def _is_a_length_of_time(name: str) -> bool:
    return _LASTS.search(name) is not None and _IS_MONEY.search(name) is None


def _type_of_input(file: TypedFile, given: ast.arg) -> Type | None:
    function = next((each for each in file.around(given) if isinstance(each, FUNCTIONS)), None)
    signature = None if function is None else file.signature(function)
    if signature is None or given.arg not in signature.arg_names:
        return None
    return signature.arg_types[signature.arg_names.index(given.arg)]


def _socket_that_may_be_gone(file: TypedFile, node: ast.AST) -> Iterator[Breach]:
    match node:
        case ast.Call(func=ast.Attribute(value=ast.Name(id=name), attr=does)) if _MAY_FIND_IT_GONE.search(does):
            around = list(file.around(node))
            function = next((each for each in around if isinstance(each, FUNCTIONS)), None)
            inputs = [] if function is None else [*function.args.args, *function.args.kwonlyargs]
            is_a_socket = any(
                each.arg == name and each.annotation is not None and _SOCKET in ast.unparse(each.annotation)
                for each in inputs
            )
            within = [item.context_expr for each in around if isinstance(each, ast.With) for item in each.items]
            if is_a_socket and _UNTIL_IT_CLOSES not in map(ast.unparse, within):
                says = f"The other end of {name} may have gone, and then this raises. Do it within until_it_closes()"
                yield Breach("websockets", file.path, node.lineno, f"{file.module}: {name}.{does}", says)
        case _:
            pass
