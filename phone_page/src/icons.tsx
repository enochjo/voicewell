// The Phone page's icons, all from one thin, rounded set and the only place it takes icons from; each is drawn in the
// colour of the text around it.
// biome-ignore lint/style/noRestrictedImports: this is the one place icons come from.
import { CaretLeft, CaretRight, Check, List, X } from "@phosphor-icons/react";

const light = { weight: "light", className: "icon", "aria-hidden": true } as const;

/** The menu's button while it is closed. */
export const MenuIcon = () => <List {...light} />;
/** The menu's button while it is open, which closes it. */
export const CloseIcon = () => <X {...light} />;
/** Back to the menu's panel from one item's own. */
export const BackIcon = () => <CaretLeft {...light} />;
/** A menu row that opens a panel of its own. */
export const OpensIcon = () => <CaretRight {...light} />;
/** The chosen row of a list. */
export const ChosenIcon = () => <Check {...light} />;

/** Every icon, by what it shows, for the specimen page. */
export const EVERY_ICON = {
  Menu: MenuIcon,
  Close: CloseIcon,
  Back: BackIcon,
  Opens: OpensIcon,
  Chosen: ChosenIcon,
} as const;
