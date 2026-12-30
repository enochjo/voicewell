import sys
from collections.abc import Iterator, Mapping, Sequence

from lint.back_doors import back_doors
from lint.blanks import blanks_for_nothing
from lint.breach import Breach, unless_accepted
from lint.catch_all import catch_alls, kinds_told_apart_by_ifs
from lint.columns import columns_of_two_kinds
from lint.copies import written_twice
from lint.deciders import deciders_that_reach_out
from lint.facts import facts_of_shared
from lint.facts_that_change import FACTS
from lint.failures import failures_told_as_nothing
from lint.files import TOP, is_shell, listed
from lint.hidden_states import hidden_states
from lint.ids import ids_let_go
from lint.kept import facts_with_two_keepers
from lint.lasting import LASTING, Lasting, effects_without_leave, leave_no_longer_needed
from lint.leads_on import states_led_elsewhere
from lint.moved_outside import states_moved_otherwise
from lint.names import empty_names
from lint.outside import doors_opened, jobs_no_longer_done, reaches_outside
from lint.owned import state_open_to_others
from lint.ports import ports_misused
from lint.saved import saved_otherwise, tables_no_longer_made
from lint.shallow import shallows
from lint.shapes import nameless_shapes
from lint.stale import states_from_before_a_wait
from lint.statements import Statement, statements_in
from lint.states_inside import states_declared_otherwise
from lint.states_outside import states_used_otherwise
from lint.sure_claims import claims_that_cant_fail
from lint.tables import sql_breaches
from lint.told import told_only_sometimes
from lint.told_twice import facts_told_twice
from lint.typed import TypedFile, typed
from lint.unions import Classes
from lint.unknown import used_unread
from lint.weak_claims import claims_that_say_little
from lint.went_wrong import failures_taken_for_answers, troubles_hidden
from lint.what_changes import facts_no_longer_there, kept_as_first_read, what_changes
from lint.what_is_saved import SAVED, Saved
from lint.written import written_past_the_list
from lint.yes_or_no import flags_handed_over

_OF_WHAT_MAY_BE = (
    *(states_declared_otherwise, states_moved_otherwise, told_only_sometimes),
    *(kept_as_first_read, deciders_that_reach_out, hidden_states, kinds_told_apart_by_ifs),
)
_OF_EACH_FILE = (
    state_open_to_others,
    facts_with_two_keepers,
    back_doors,
    flags_handed_over,
    blanks_for_nothing,
    facts_told_twice,
    facts_of_shared,
    nameless_shapes,
    empty_names,
    ports_misused,
    written_past_the_list,
    failures_told_as_nothing,
    failures_taken_for_answers,
    troubles_hidden,
    written_twice,
    ids_let_go,
    reaches_outside,
    used_unread,
    claims_that_cant_fail,
    claims_that_say_little,
)


def breaches_by_type(
    files: Sequence[TypedFile], *, facts: Mapping[str, str], tables: Mapping[str, Saved], lasting: Lasting
) -> Iterator[Breach]:
    classes = Classes(files)
    found = list(statements_in(files))
    statements = [each for each in found if isinstance(each, Statement)]
    for rule in _OF_WHAT_MAY_BE:
        yield from rule(classes)
    yield from effects_without_leave(classes, lasting)
    yield from states_from_before_a_wait(classes, lasting)
    yield from what_changes(classes, facts)
    yield from saved_otherwise(classes, statements, tables)
    yield from states_led_elsewhere(classes, tables)
    yield from states_used_otherwise(classes, tables)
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
    listed_for_nothing = [
        *facts_no_longer_there(files),
        *tables_no_longer_made(files),
        *jobs_no_longer_done(files),
        *doors_opened(files),
        *leave_no_longer_needed(files),
    ]
    yield from unless_accepted(
        [*breaches_by_type(files, facts=FACTS, tables=SAVED, lasting=LASTING), *listed_for_nothing, *catch_alls(python)]
    )


if __name__ == "__main__":
    said = list(_said())
    print(*said, sep="\n")
    sys.exit(1 if said else 0)
