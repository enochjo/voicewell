"""scripts/credits' subcommands, the owner's way to see Accounts' Credits and Receipts and to give and take back Gifts,
each given its words, the Accounts and their Credits, and returning what it prints."""

import argparse
import sys
from collections.abc import Sequence
from decimal import Decimal, InvalidOperation

from voicewell.accounts import Account, Accounts
from voicewell.credits import DELETED, Credits, dollars


def credits_command(arguments: Sequence[str], accounts: Accounts, credits: Credits) -> str:
    """What scripts/credits prints, given its words after the command's name. Stops, saying why, when no Account has
    the email given or an amount isn't one."""
    parser = argparse.ArgumentParser(
        prog="scripts/credits", description="Accounts' Credits and Receipts, and the owner's Gifts."
    )
    subcommands = parser.add_subparsers(dest="subcommand", required=True)
    subcommands.add_parser(
        "accounts",
        help="every Account, with its Credits and how many of them are Gifts, and deleted Accounts' together",
    )
    receipts = subcommands.add_parser("receipts", help="every Receipt of the sessions an Account hosted, newest first")
    receipts.add_argument("email", help="the Account's Google email, as accounts shows it")
    for name, purpose in (("gift", "give an Account a Gift"), ("take-back", "take back an Account's unspent Gifts")):
        subcommand = subcommands.add_parser(name, help=purpose)
        subcommand.add_argument("email", help="the Account's Google email, as accounts shows it")
        subcommand.add_argument("amount", type=_cents, help="in dollars, such as 5 or 2.50")
        subcommand.add_argument("note", nargs="+", help="why, kept with it and shown to the Account")
    words = parser.parse_args(arguments)
    match words.subcommand:
        case "accounts":
            listed = [(f"{account.email} ({account.name})", account.id) for account in accounts.every_account()]
            if credits.history(DELETED):
                listed.append(("Deleted Accounts", DELETED))
            return "".join(
                f"{who}: {dollars(credits.held(id_))} of Credits, {dollars(credits.gifts_unspent(id_))} of them Gifts "
                "unspent.\n"
                for who, id_ in listed
            )
        case "receipts":
            return "".join(
                f"{receipt}\n\n" for receipt in credits.worded_receipts(_with_email(accounts, words.email).id)
            )
        case "gift":
            account = _with_email(accounts, words.email)
            credits.give_gift(account.id, words.amount, " ".join(words.note))
            return (
                f"Gave {account.email} a Gift of {dollars(words.amount)}. Their Credits are now "
                f"{dollars(credits.held(account.id))}.\n"
            )
        case "take-back":
            account = _with_email(accounts, words.email)
            taken = credits.take_back_gift(account.id, words.amount, " ".join(words.note))
            return (
                f"Took back {dollars(taken)} of {account.email}'s Gifts. Their Credits are now "
                f"{dollars(credits.held(account.id))}.\n"
            )
        case unknown:
            # argparse has already refused any other.
            raise AssertionError(unknown)


def _cents(amount: str) -> int:
    """`amount`, dollars as the owner typed them, such as 5, $5 or 2.50, in cents."""
    try:
        cents = Decimal(amount.removeprefix("$")) * 100
    except InvalidOperation:
        raise argparse.ArgumentTypeError(f"{amount} isn't an amount of dollars") from None
    if cents <= 0 or cents != cents.to_integral_value():
        raise argparse.ArgumentTypeError(f"{amount} isn't a whole number of cents above nothing")
    return int(cents)


def _with_email(accounts: Accounts, email: str) -> Account:
    """The Account whose Google email is `email`, or stops, saying none has."""
    found = next((account for account in accounts.every_account() if account.email == email), None)
    if found is None:
        sys.exit(f"No Account has the email {email}. scripts/credits accounts lists every Account.")
    return found
