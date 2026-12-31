import {
  ArrowCounterClockwise,
  ArrowDown,
  ArrowRight,
  CaretDown,
  CaretLeft,
  Coins,
  IdentificationBadge,
  Microphone,
  MicrophoneSlash,
  Plus,
  Question,
  Receipt,
  SignOut,
  StopCircle,
  Translate,
  Trash,
  User,
  UserPlus,
  UserSound,
  Waveform,
  X,
} from "@phosphor-icons/react";

const light = { weight: "light", className: "icon", "aria-hidden": true } as const;

const small = { ...light, weight: "bold" } as const;

export const FoldIcon = () => <CaretDown {...light} />;
export const PickIcon = () => <CaretDown {...small} />;
export const AboutIcon = () => <Question {...light} />;
export const LanguageIcon = () => <Translate {...light} />;
export const TranslatedIcon = () => <Translate {...light} />;
export const MicIcon = () => <Microphone {...light} />;
export const TabMicIcon = () => <Microphone {...small} />;
export const TabMicOffIcon = () => <MicrophoneSlash {...small} />;
export const TabArrowIcon = () => <CaretLeft {...small} />;
export const GetsIcon = () => <ArrowRight {...light} aria-hidden={false} aria-label="gets" role="img" />;
export const LatestIcon = () => <ArrowDown {...small} />;
export const TrashIcon = () => <Trash {...light} />;
export const InviteIcon = () => <UserPlus {...light} />;
export const RememberedIcon = () => <UserSound {...light} />;
export const RefundIcon = () => <ArrowCounterClockwise {...light} />;
export const SignOutIcon = () => <SignOut {...light} />;
export const SpeechModelsIcon = () => <Waveform {...light} />;
export const PersonIcon = () => <User {...light} />;
export const NewGroupIcon = () => <Plus {...light} />;
export const RemoveIcon = () => <X {...small} />;

export const ReceiptIcon = () => <Receipt {...light} />;
export const CreditsIcon = () => <Coins {...light} />;
export const BecomeMemberIcon = () => <IdentificationBadge {...light} />;
export const EndSessionIcon = () => <StopCircle {...light} />;
