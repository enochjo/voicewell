"""Every ask a Phone page makes of the Front desk, on one list, with what it carries and what it may be answered. The page's
types and reader are generated from it."""

from base64 import b64decode
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from voicewell.front_desk.credits import BuyOffer
from voicewell.front_desk.credits.tabs import Receipt
from voicewell.front_desk.groups import Group, GroupId
from voicewell.front_desk.sessions import AllRoomsBusy, OnItsWay, Ready, SessionOver, StartFailed, YourSession

if TYPE_CHECKING:
    from typing_extensions import TypeForm

# How many random bytes a Phone page makes a Host key of, sent in base64: too many to guess.
KEY_BYTES = 32


def is_a_key(key: str) -> bool:
    """Whether `key` is as hard to guess as a Host key a Phone page makes."""
    try:
        return len(b64decode(key, validate=True)) == KEY_BYTES
    except ValueError:
        return False


# Signing in.


@dataclass(frozen=True)
class BySomeoneSignedIn:
    """Carried by every ask only someone signed in may make: the mark they were given as they signed in. Each is answered
    SignedOut when `sign_in` signs no one in, as after signing out or deleting the Account on another Phone."""

    sign_in: str


@dataclass(frozen=True)
class SeeAccount:
    """Who the Phone is signed in as, with the mark it keeps, None for none."""

    sign_in: str | None


@dataclass(frozen=True)
class SignIn:
    """Signs in with the ID token Google's sign-in button gave the Phone."""

    google_id_token: str


@dataclass(frozen=True)
class SignOut:
    """Signs out, so the mark `sign_in` works nowhere any more."""

    sign_in: str


@dataclass(frozen=True)
class AccountShown:
    """The Account signed in to with the mark `sign_in`, which the Phone keeps. `refundable` is what a refund would pay back
    now, and `refunded` what was since Credits were last bought. `receipts` are newest first. `buy_offers` is empty while
    the Account may not buy, and `buy_terms` says what is taken from a payment. `groups` are in the order made."""

    sign_in: str
    groups: tuple[Group, ...]
    credits: str
    refundable: str | None
    refunded: str | None
    receipts: tuple[Receipt, ...]
    buy_offers: tuple[BuyOffer, ...]
    buy_terms: str


@dataclass(frozen=True)
class SignedOut:
    """The Phone is signed in to no Account, and signs in with Google's button for the client `google_client_id`."""

    google_client_id: str


# The Account's Groups and money.


@dataclass(frozen=True)
class MakeGroup(BySomeoneSignedIn):
    """Makes a Group named `name`, as typed, with the Account its only Member."""

    name: str


@dataclass(frozen=True)
class GroupMade:
    """The new Group."""

    group: Group


@dataclass(frozen=True)
class BecomeAMember(BySomeoneSignedIn):
    """Makes the Account a Member of the Group whose session has the Guests' key `guest_key`, while the session runs or just
    after it ends."""

    guest_key: str


@dataclass(frozen=True)
class BecameAMember:
    """The Account is a Member of `group`, now or already."""

    group: Group


@dataclass(frozen=True)
class MembershipRefused:
    """The Account didn't become a Member, with `why` in words for the Guest."""

    why: str


@dataclass(frozen=True)
class Buy(BySomeoneSignedIn):
    """Buys the Credits of the offer at the place `offer`, from 0, among those the Account was shown."""

    offer: int


@dataclass(frozen=True)
class CheckoutOpened:
    """The Phone pays on Stripe's Checkout page at `address`, which comes back to the Phone page."""

    address: str


@dataclass(frozen=True)
class Refund(BySomeoneSignedIn):
    """Pays all the Account's unused bought Credits back to the cards they were bought with."""


@dataclass(frozen=True)
class DeleteAccount(BySomeoneSignedIn):
    """Deletes the Account, refunding its unused bought Credits."""


@dataclass(frozen=True)
class EndSessionFirst:
    """Nothing was refunded or deleted, as a session the Account hosts may still cost it Credits."""


# Starting a session, getting into it and ending it.


@dataclass(frozen=True)
class StartSession(BySomeoneSignedIn):
    """Starts a session for the Group `group`, or joins the one it has. `host_key` is new, made by the page for this start
    alone, so the page can follow, end and get into it though no answer comes."""

    group: GroupId
    host_key: str


@dataclass(frozen=True)
class FollowStart:
    """How the start of the session with the Host or Guests' key `key` goes. A page that lost its session asks it too."""

    key: str


@dataclass(frozen=True)
class EndOrCancel:
    """Ends the session with the Host key `host_key` for everyone, or its start."""

    host_key: str


@dataclass(frozen=True)
class BillingStopped:
    """No session with that Host key costs its Host any more, or ever did."""


@dataclass(frozen=True)
class SeeReceipt:
    """The Receipt of the session with the Host key `host_key`, there from moments after it ends."""

    host_key: str


@dataclass(frozen=True)
class NoReceiptYet:
    """No ended session known has that Host key."""


@dataclass(frozen=True)
class Ask[Asked, Answer]:
    """One ask, made by POST at `path`: a record of the class `asked`, whose kind names the ask, answered by one of `answers`.
    Only someone signed in may make one whose record is BySomeoneSignedIn; anyone may make another, whose keys say what it opens."""

    path: str
    asked: type[Asked]
    answers: "TypeForm[Answer]"


SEE_ACCOUNT = Ask("/account", SeeAccount, AccountShown | SignedOut)
SIGN_IN = Ask("/sign-in", SignIn, AccountShown | SignedOut)
SIGN_OUT = Ask("/sign-out", SignOut, SignedOut)
MAKE_GROUP = Ask("/groups/new", MakeGroup, GroupMade | SignedOut)
BECOME_A_MEMBER = Ask("/groups/join", BecomeAMember, BecameAMember | MembershipRefused | SignedOut)
BUY = Ask("/buy", Buy, CheckoutOpened | SignedOut)
REFUND = Ask("/refund", Refund, AccountShown | EndSessionFirst | SignedOut)
DELETE_ACCOUNT = Ask("/account/delete", DeleteAccount, EndSessionFirst | SignedOut)
START_SESSION = Ask("/sessions", StartSession, YourSession | AllRoomsBusy | SignedOut)
FOLLOW_START = Ask("/sessions/progress", FollowStart, OnItsWay | Ready | StartFailed | SessionOver)
END_OR_CANCEL = Ask("/sessions/end", EndOrCancel, BillingStopped)
SEE_RECEIPT = Ask("/sessions/receipt", SeeReceipt, Receipt | NoReceiptYet)

# Every ask above, in that order.
ASKS: Sequence[Ask[Any, Any]] = tuple(named for named in [*globals().values()] if isinstance(named, Ask))
