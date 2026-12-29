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
from lint.given import states_kept_otherwise
from lint.hidden_in_a_state import states_inside_a_state
from lint.hidden_states import hidden_states
from lint.ids import ids_let_go
from lint.kept import facts_with_two_keepers
from lint.moves_outside import broken_machines
from lint.outside import jobs_no_longer_done, reaches_outside
from lint.owned import state_changed_from_outside
from lint.rows import kinds_picked_in_sql, kinds_read_as_text, rows_changed_beside_a_move
from lint.saved import states_saved_otherwise
from lint.secrets_kept import secrets_logged
from lint.shallow import shallows
from lint.stale import states_from_before_a_wait, states_handed_to_later
from lint.statements import Statement, statements_in
from lint.sure_claims import claims_that_cant_fail
from lint.tables import sql_breaches
from lint.told import told_otherwise
from lint.told_twice import changeable_at_the_top, facts_told_twice
from lint.typed import TypedFile, typed
from lint.unions import Classes
from lint.unknown import used_unread
from lint.words_for_states import states_told_in_words
from lint.yes_or_no import flags_handed_over

_OF_WHAT_MAY_BE = (
    *(broken_machines, deciders_that_reach_out, hidden_states, states_inside_a_state, told_otherwise),
    *(states_from_before_a_wait, states_handed_to_later, states_kept_otherwise, kinds_told_apart_by_ifs),
)
_OF_ROWS = (
    *(states_saved_otherwise, kept_beside_a_state, rows_changed_beside_a_move),
    *(kinds_picked_in_sql, kinds_read_as_text),
)
_OF_EACH_FILE = (
    states_told_in_words,
    state_changed_from_outside,
    facts_with_two_keepers,
    back_doors,
    flags_handed_over,
    blanks_for_nothing,
    facts_told_twice,
    changeable_at_the_top,
    secrets_logged,
    failures_told_as_nothing,
    ids_let_go,
    reaches_outside,
    used_unread,
    claims_that_cant_fail,
)


def breaches_by_type(files: Sequence[TypedFile]) -> Iterator[Breach]:
    classes = Classes(files)
    found = list(statements_in(files))
    statements = [each for each in found if isinstance(each, Statement)]
    for rule in _OF_WHAT_MAY_BE:
        yield from rule(classes)
    for rule_of_rows in _OF_ROWS:
        yield from rule_of_rows(classes, statements)
    yield from (each for each in found if isinstance(each, Breach))
    yield from sql_breaches(files, statements)
    yield from columns_of_two_kinds(statements)
    for rule_of_files in _OF_EACH_FILE:
        yield from rule_of_files(files)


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
