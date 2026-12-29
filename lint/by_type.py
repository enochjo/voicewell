import sys
from collections.abc import Iterator, Sequence

from lint.back_doors import back_doors
from lint.beside import kept_beside_a_state
from lint.blanks import blanks_for_nothing
from lint.breach import Breach, unless_accepted
from lint.catch_all import catch_alls, kinds_told_apart_by_ifs
from lint.columns import columns_of_two_kinds
from lint.deciders import deciders_that_reach_out
from lint.failures import failures_told_as_nothing
from lint.files import TOP, is_shell, listed
from lint.hidden_states import hidden_states
from lint.ids import ids_let_go
from lint.kept import facts_with_two_keepers
from lint.moves_outside import broken_machines
from lint.outside import jobs_no_longer_done, reaches_outside
from lint.owned import state_changed_from_outside
from lint.saved import states_saved_otherwise
from lint.shallow import shallows
from lint.statements import Statement, statements_in
from lint.sure_claims import claims_that_cant_fail
from lint.tables import sql_breaches
from lint.typed import TypedFile, typed
from lint.unions import Classes
from lint.unknown import used_unread
from lint.words_for_states import states_told_in_words
from lint.yes_or_no import flags_handed_over


def breaches_by_type(files: Sequence[TypedFile]) -> Iterator[Breach]:
    classes = Classes(files)
    found = list(statements_in(files))
    statements = [each for each in found if isinstance(each, Statement)]
    yield from (each for each in found if isinstance(each, Breach))
    yield from broken_machines(classes)
    yield from deciders_that_reach_out(classes)
    yield from hidden_states(classes)
    yield from states_told_in_words(files)
    yield from kinds_told_apart_by_ifs(classes)
    yield from state_changed_from_outside(files)
    yield from facts_with_two_keepers(files)
    yield from back_doors(files)
    yield from sql_breaches(files, statements)
    yield from states_saved_otherwise(classes, statements)
    yield from kept_beside_a_state(classes, statements)
    yield from flags_handed_over(files)
    yield from blanks_for_nothing(files)
    yield from failures_told_as_nothing(files)
    yield from ids_let_go(files)
    yield from columns_of_two_kinds(statements)
    yield from reaches_outside(files)
    yield from used_unread(files)
    yield from claims_that_cant_fail(files)


def _said() -> Iterator[str]:
    read = {path: (TOP / path).read_text() for path in listed() if path.suffix == ".py" or is_shell(path)}
    python = {path: body for path, body in read.items() if path.suffix == ".py"}
    ours = {path: body for path, body in python.items() if path.parts[0] in {"src", "scripts"}}
    files = typed(ours)
    yield from shallows(files, shell="\n".join(body for path, body in read.items() if path not in ours))
    yield from unless_accepted([*breaches_by_type(files), *jobs_no_longer_done(files), *catch_alls(python)])


if __name__ == "__main__":
    said = list(_said())
    print(*said, sep="\n")
    sys.exit(1 if said else 0)
