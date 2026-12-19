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
  List,
  Microphone,
  Receipt,
  SignOut,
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
/** Back to the menu's panel from one item's own. */
export const BackIcon = () => <CaretLeft {...light} />;
/** A menu row that opens a panel of its own. */
export const OpensIcon = () => <CaretRight {...light} />;
/** A row that folds open what is under it, pointing up once it has. */
export const FoldIcon = () => <CaretDown {...light} />;
/** The chosen row of a list. */
export const ChosenIcon = () => <Check {...light} />;
/** I speak: the language a reader reads and speaks. */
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

/** A Receipt, the Account's Receipts, or what a session cost. */
export const ReceiptIcon = () => <Receipt {...light} />;
/** Credits, the Account's or a session's. */
export const CreditsIcon = () => <Coins {...light} />;
/** Becoming a member of a Group. */
export const BecomeMemberIcon = () => <UserPlus {...light} />;

/** Every icon, by what it shows, for the specimen page. */
export const EVERY_ICON = {
  Menu: MenuIcon,
  Close: CloseIcon,
  Back: BackIcon,
  Opens: OpensIcon,
  Fold: FoldIcon,
  Chosen: ChosenIcon,
  Language: LanguageIcon,
  Mic: MicIcon,
  Group: GroupIcon,
  Trash: TrashIcon,
  Invite: InviteIcon,
  Buy: BuyIcon,
  Refund: RefundIcon,
  "Sign out": SignOutIcon,
  Person: PersonIcon,
  Receipt: ReceiptIcon,
  Credits: CreditsIcon,
  "Become member": BecomeMemberIcon,
} as const;
