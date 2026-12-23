// The Phone page's icons, all from one set. Each is drawn in the colour of the text around it.
// biome-ignore-all lint/style/noRestrictedImports: this is the one place icons come from.
import {
  ArrowCounterClockwise,
  CaretDown,
  CaretLeft,
  Coins,
  IdentificationBadge,
  Microphone,
  MicrophoneSlash,
  Receipt,
  SignOut,
  StopCircle,
  Translate,
  Trash,
  User,
  UserPlus,
} from "@phosphor-icons/react";

const light = { weight: "light", className: "icon", "aria-hidden": true } as const;

// Drawn small, on the Menu's tab, where thin lines would fade.
const small = { ...light, weight: "bold" } as const;

/** A row that folds open what is under it, pointing up once it has. */
export const FoldIcon = () => <CaretDown {...light} />;
/** My language: the language a reader reads and speaks. */
export const LanguageIcon = () => <Translate {...light} />;
/** The mic. */
export const MicIcon = () => <Microphone {...light} />;
/** The Menu's tab: the mic on, or off, and which way the Menu goes. */
export const TabMicIcon = () => <Microphone {...small} />;
export const TabMicOffIcon = () => <MicrophoneSlash {...small} />;
export const TabArrowIcon = () => <CaretLeft {...small} />;
/** Deleting, as the Account. */
export const TrashIcon = () => <Trash {...light} />;
/** Inviting people into the session. */
export const InviteIcon = () => <UserPlus {...light} />;
/** A refund of bought Credits. */
export const RefundIcon = () => <ArrowCounterClockwise {...light} />;
/** Signing out. */
export const SignOutIcon = () => <SignOut {...light} />;
/** Someone with no voice yet, in the circle beside their Bubble; and the Account, at its balance. */
export const PersonIcon = () => <User {...light} />;

/** The Account's latest Receipt. */
export const ReceiptIcon = () => <Receipt {...light} />;
/** Credits, the Account's or a session's. */
export const CreditsIcon = () => <Coins {...light} />;
/** Becoming a Member of the session's Group: a badge, apart from inviting people. */
export const BecomeMemberIcon = () => <IdentificationBadge {...light} />;
/** Ending the session for everyone: a stop. */
export const EndSessionIcon = () => <StopCircle {...light} />;
