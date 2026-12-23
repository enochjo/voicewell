// The Stress states each Screen is drawn in, the iPhones they are on, and where Safari's controls, the notch, the home bar
// and the keyboard are on each.

// A box, in CSS pixels from the page's top left, or from the phone's where it says so.
export interface Box {
  readonly x: number;
  readonly y: number;
  readonly width: number;
  readonly height: number;
}

// One way a Screen is drawn.
export interface StressState {
  readonly name: string;
  readonly phone: keyof typeof PHONES;
  readonly toolbar: "shown" | "collapsed";
  // The body's, in CSS pixels.
  readonly textSize: number;
  readonly figures: "usual" | "longest";
  readonly keyboard: boolean;
  // Where it is drawn scrolled to as well.
  readonly scrolled: readonly ("middle" | "bottom")[];
}

// How a Screen usually is: at the default text size on the owner's screen size.
export const STANDARD: StressState = {
  name: "standard",
  phone: "iPhone 15 Pro",
  toolbar: "shown",
  textSize: 17,
  figures: "usual",
  keyboard: false,
  scrolled: ["middle", "bottom"],
};
const USUAL: StressState = { ...STANDARD, scrolled: [] };
// The largest the text-size setting offers without Larger Accessibility Sizes, iOS's xxxLarge.
const LARGEST_TEXT = 23;
// Every Stress state a Screen is drawn in.
export const STATES: readonly StressState[] = [
  STANDARD,
  // Scrolled so the page's end is seen clear of the home bar.
  { ...USUAL, name: "toolbar collapsed", toolbar: "collapsed", scrolled: ["bottom"] },
  { ...USUAL, name: "keyboard up", keyboard: true },
  { ...USUAL, name: "keyboard up, smallest phone", phone: "iPhone SE", keyboard: true },
  { ...USUAL, name: "largest text", textSize: LARGEST_TEXT },
  { ...USUAL, name: "largest text, smallest phone", phone: "iPhone SE", textSize: LARGEST_TEXT },
  { ...USUAL, name: "smallest phone", phone: "iPhone SE" },
  { ...USUAL, name: "longest figures, toolbar collapsed", figures: "longest", toolbar: "collapsed" },
  { ...USUAL, name: "longest figures, smallest phone", figures: "longest", phone: "iPhone SE" },
];

// An iPhone as the page meets it, upright in Safari, in CSS pixels from the screen's top left.
export interface Handset {
  // Its name in Playwright.
  readonly device: string;
  readonly width: number;
  readonly height: number;
  // Where the page starts, and where it ends with Safari's toolbar shown. Collapsed, it ends with the screen.
  readonly pageTop: number;
  readonly pageBottom: number;
  // How tall the safe area at the bottom is with the toolbar collapsed.
  readonly safeBottom: number;
  readonly keyboard: number;
  readonly notch: Box | null;
  readonly homeBar: Box | null;
}
// Measured, but where marked guessed: UIKit's safe area at the bottom, the owner's iPhone 15 Pro's keyboard with its
// AutoFill bar, and Apple's island and home bar.
export const PHONES = {
  "iPhone 15 Pro": {
    device: "iPhone 15 Pro",
    width: 393,
    height: 852,
    // Measured on a screenshot of the owner's iPhone 14 Pro, the same size, with Safari's controls compact.
    pageTop: 59,
    pageBottom: 754,
    safeBottom: 34,
    keyboard: 386,
    notch: { x: (393 - 126) / 2, y: 11, width: 126, height: 37 },
    homeBar: { x: (393 - 134) / 2, y: 852 - 13, width: 134, height: 5 },
  },
  // The newer one, of 2020 and 2022.
  "iPhone SE": {
    device: "iPhone SE (3rd gen)",
    width: 375,
    height: 667,
    // Guessed: between its status bar and Safari's address bar, 50, and its buttons, 44.
    pageTop: 20,
    pageBottom: 667 - 50 - 44,
    safeBottom: 0,
    keyboard: 260 + 50,
    notch: null,
    homeBar: null,
  },
} as const satisfies Readonly<Record<string, Handset>>;

// How the page sits on its phone, in CSS pixels from the page's top left.
export interface Surroundings {
  readonly height: number;
  // How far above the page's bottom Safari says the home bar's safe area starts.
  readonly safeBottom: number;
  // The notch, above the page, and the home bar, where the page reaches it.
  readonly hardware: readonly Box[];
  readonly keyboard: Box | null;
}
export function surroundingsIn({ phone, toolbar, keyboard }: StressState): Surroundings {
  const its: Handset = PHONES[phone];
  const collapsed = toolbar === "collapsed";
  // That the page ends with the screen once the toolbar collapses is guessed.
  const height = (collapsed ? its.height : its.pageBottom) - its.pageTop;
  const y = its.height - its.keyboard - its.pageTop;
  return {
    height,
    safeBottom: collapsed ? its.safeBottom : 0,
    hardware: [its.notch, collapsed ? its.homeBar : null]
      .filter((part) => part !== null)
      .map((part) => ({ ...part, y: part.y - its.pageTop })),
    keyboard: keyboard ? { x: 0, y, width: its.width, height: height - y } : null,
  };
}
