import type { StressState } from "./phone";

/** @public The Stress states: at rest, then each changed one way, scrolled so the page's end is seen clear of the home bar; the
 * QR code measured at rest, largest text and smallest phone; a glide caught on the smallest, which fills soonest. */
export const AT_REST: StressState = {
  name: "at rest",
  phone: "iPhone 15 Pro",
  toolbar: "shown",
  textSize: 17,
  figures: "usual",
  keyboard: false,
  scrolled: [],
  codeMeasured: true,
  glideCaught: false,
};
/** @public The largest the text-size setting offers without Larger Accessibility Sizes, iOS's xxxLarge. */
export const LARGEST_TEXT: StressState = { ...AT_REST, name: "largest text", textSize: 23 };
/** @public The phone with least room. */
export const SMALLEST_PHONE: StressState = {
  ...AT_REST,
  name: "smallest phone",
  phone: "iPhone SE",
  glideCaught: true,
};
/** @public Every Stress state each Screen is drawn in. */
export const STATES: readonly StressState[] = [
  {
    ...AT_REST,
    scrolled: [
      { name: "scrolled to the middle", to: "middle" },
      { name: "scrolled to the bottom", to: "bottom" },
    ],
  },
  {
    ...AT_REST,
    name: "toolbar collapsed",
    toolbar: "collapsed",
    codeMeasured: false,
    scrolled: [{ name: "toolbar collapsed, scrolled to the bottom", to: "bottom" }],
  },
  { ...AT_REST, name: "keyboard up", keyboard: true, codeMeasured: false },
  { ...SMALLEST_PHONE, name: "keyboard up, smallest phone", keyboard: true, codeMeasured: false, glideCaught: false },
  LARGEST_TEXT,
  { ...LARGEST_TEXT, name: "largest text, toolbar collapsed", toolbar: "collapsed", codeMeasured: false },
  SMALLEST_PHONE,
  {
    ...AT_REST,
    name: "largest phone, toolbar collapsed",
    phone: "iPhone 15 Pro Max",
    toolbar: "collapsed",
    codeMeasured: false,
  },
  {
    ...AT_REST,
    name: "longest figures, toolbar collapsed",
    figures: "longest",
    toolbar: "collapsed",
    codeMeasured: false,
  },
];
