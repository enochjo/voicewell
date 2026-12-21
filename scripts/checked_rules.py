"""The rules' map to their checks. `check` fails, saying what is wrong, when a rule a standards document marks checked
names no Static check by its id, names one scripts/check doesn't run, or scripts/check runs a check no checked rule
names. `rules <id>` prints each checked rule that names that check, as "It breaks <document>, <rule>."."""

import re
import sys
from dataclasses import dataclass

from project_settings import ROOT

# A rule is a paragraph opening with its name in bold, after a ★ if it is never breached.
RULE = re.compile(r"^(?:★ )?\*\*(?P<name>[^*]+?)\.?\*\*")
# How a rule is held, in italics at its paragraph's end.
HELD = re.compile(r"(?<!\*)\*(?P<held>[^*]+)\*\s*$")
CHECKED = re.compile(r"\bchecked\b", re.IGNORECASE)
CHECK_ID = re.compile(r"`([a-z0-9]+(?:-[a-z0-9]+)*)`")
# Each check scripts/check runs, as `check <id> "<name>" <command>...`.
RUN_CHECK = re.compile(r"^check ([a-z0-9-]+) ", re.MULTILINE)


@dataclass(frozen=True)
class CheckedRule:
    document: str
    name: str
    checks: list[str]


def checked_rules() -> list[CheckedRule]:
    """Every rule marked checked in a standards document at the root, with the checks it names."""
    rules = []
    for document in sorted(ROOT.glob("*_STANDARDS.md")):
        for paragraph in re.split(r"\n\s*\n", document.read_text()):
            rule, held = RULE.match(paragraph.strip()), HELD.search(paragraph.strip())
            if rule and held and CHECKED.search(held["held"]):
                rules.append(CheckedRule(document.name, rule["name"], CHECK_ID.findall(held["held"])))
    return rules


def run_checks() -> list[str]:
    return RUN_CHECK.findall((ROOT / "scripts/check").read_text())


def map_breaches() -> list[str]:
    rules, checks = checked_rules(), run_checks()
    named = {check for rule in rules for check in rule.checks}
    return [
        *(
            f'{rule.document}: "{rule.name}" is checked, but names no check: name the id of each check that holds it, '
            "in backticks, where it says how it is held."
            for rule in rules
            if not rule.checks
        ),
        *(
            f'{rule.document}: "{rule.name}" names {check}, which scripts/check doesn\'t run.'
            for rule in rules
            for check in rule.checks
            if check not in checks
        ),
        *(
            f"scripts/check runs {check}, but no checked rule names it: name it where the rule it holds says how it is "
            "held."
            for check in checks
            if check not in named
        ),
    ]


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["check"]:
            breaches = map_breaches()
            for breach in breaches:
                print(breach)
            sys.exit(1 if breaches else 0)
        case ["rules", check]:
            for rule in checked_rules():
                if check in rule.checks:
                    print(f"It breaks {rule.document}, {rule.name}.")
        case _:
            sys.exit("Usage: checked_rules.py check | rules <check id>")
