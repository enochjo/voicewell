import ast
import re
from collections.abc import Iterator, Sequence

from lint.breach import Breach
from lint.ids import ids_in
from lint.rules import stands_in
from lint.typed import TypedFile, values_given
from lint.unions import fields_of, is_a_record

_OPENS_A_DOOR = frozenset({"AudioKey", "GuestKey", "HostKey", "SignInMark"})
_NAMES_A_SECRET = re.compile(r"(?:^|_)(?:emails?|keys?|mark|passwords?|secrets?|sign_in|tokens?)$")


def secrets_logged(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file in files:
        for call in () if stands_in(file.path) else file.nodes:
            for told in _told_in(call) if isinstance(call, ast.Call) and _is_a_log(file, call) else ():
                if _is_secret(file, told):
                    what = ast.unparse(told)
                    says = f"The log would keep {what}, which a person or a door is known by. Log a number instead"
                    yield Breach("logs", file.path, told.lineno, f"{file.module}: {what}", says)


def _told_in(call: ast.Call) -> list[ast.Name | ast.Attribute]:
    parts = [part for given in values_given(call) for part in ast.walk(given)]
    return [part for part in parts if isinstance(part, ast.Name | ast.Attribute)]


def _is_a_log(file: TypedFile, call: ast.Call) -> bool:
    return isinstance(call.func, ast.Attribute) and any(
        made.fullname == "logging.Logger" for made in file.classes_of(call.func.value)
    )


def _is_secret(file: TypedFile, told: ast.Name | ast.Attribute) -> bool:
    name = told.id if isinstance(told, ast.Name) else told.attr
    is_a_key = any(each.type.name in _OPENS_A_DOOR for each in ids_in(file.type_of(told)))
    is_whole = not isinstance(file.holders.get(told), ast.Attribute)
    held = [field for made in file.classes_of(told) if is_whole and is_a_record(made) for field in fields_of(made)]
    return is_a_key or any(_NAMES_A_SECRET.search(each) for each in (name, *held))
