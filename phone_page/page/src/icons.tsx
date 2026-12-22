// The Phone page's icons, all from one thin, rounded set and the only place it takes icons from; each is drawn in the
// colour of the text around it.
// biome-ignore-all lint/style/noRestrictedImports: this is the one place icons come from.
import {
  ArrowCounterClockwise,
  CaretDown,
  CaretLeft,
  CaretRight,
  Check,
  Coins,
  CreditCard,
  IdentificationBadge,
  List,
  Microphone,
  Receipt,
  SignOut,
  StopCircle,
  Tag,
  Translate,
  Trash,
  User,
  UserPlus,
  UsersThree,
  X,
} from "@phosphor-icons/react";

const light = { weight: "light", className: "icon", "aria-hidden": true } as const;

/** The menu's button while it is closed. */
export const MenuIcon = () => <List {...light} />;
/** The menu's button while it is open, which closes it. */
export const CloseIcon = () => <X {...light} />;
/** Back to the menu's rows from one row's own page. */
export const BackIcon = () => <CaretLeft {...light} />;
/** A menu row that opens a page of its own. */
export const OpensIcon = () => <CaretRight {...light} />;
/** A row that folds open what is under it, pointing up once it has. */
export const FoldIcon = () => <CaretDown {...light} />;
/** The chosen row of a list. */
export const ChosenIcon = () => <Check {...light} />;
/** My language: the language a reader reads and speaks. */
export const LanguageIcon = () => <Translate {...light} />;
/** The mic. */
export const MicIcon = () => <Microphone {...light} />;
/** A Group of people. */
export const GroupIcon = () => <UsersThree {...light} />;
/** Deleting, as the Account. */
export const TrashIcon = () => <Trash {...light} />;
/** Inviting people into the session. */
export const InviteIcon = () => <UserPlus {...light} />;
/** Buying Credits. */
export const BuyIcon = () => <CreditCard {...light} />;
/** A refund of bought Credits. */
export const RefundIcon = () => <ArrowCounterClockwise {...light} />;
/** Signing out. */
export const SignOutIcon = () => <SignOut {...light} />;
/** Someone whose Voice has no Voice name yet, in the round mark beside their Bubble. */
export const PersonIcon = () => <User {...light} />;

/** A Receipt, or the Account's Receipts. */
export const ReceiptIcon = () => <Receipt {...light} />;
/** What a session cost: a price tag. */
export const CostIcon = () => <Tag {...light} />;
/** Credits, the Account's or a session's. */
export const CreditsIcon = () => <Coins {...light} />;
/** Becoming a Member of the session's Group: a badge, apart from the Group's own icon and from inviting people. */
export const BecomeMemberIcon = () => <IdentificationBadge {...light} />;
/** Ending the session for everyone: a stop, apart from the ✕ that closes the menu. */
export const EndSessionIcon = () => <StopCircle {...light} />;
