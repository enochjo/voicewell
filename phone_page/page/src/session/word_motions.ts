import { isShownFromTheRight } from "../core/words";
import { timed } from "../look/motion";
import { tokenNumber } from "../look/token_values";
import { type BubbleSlides, type Places, placesIn } from "./bubble_slides";
import { partAround, partIn, slidingIn } from "./session_parts";

const SLIDES = timed("--motion-word-slides", "--ease-growing");
const GOES = timed("--motion-word-goes", "--ease-slowing");
const COMES = timed("--motion-word-comes", "--ease-slowing");
const clearsFirst = (): readonly Keyframe[] => [
  { opacity: 0 },
  { opacity: 0, offset: tokenNumber("--word-clears") },
  { opacity: 1 },
];
const SAME_LINE = 4;

interface Standing {
  readonly element: HTMLElement;
  readonly typed: string | null;
}

export interface Crossing {
  readonly gone: readonly Standing[];
  readonly come: readonly Standing[];
}

interface SlidingLine {
  readonly line: HTMLElement;
  readonly slides: BubbleSlides;
}

export function movesOn(
  { line, slides }: SlidingLine,
  words: readonly HTMLElement[],
): (now: readonly Standing[], crossings: readonly Crossing[]) => void {
  const [said, bubble] = [partAround(line, "said"), partAround(line, "bubble")];
  const icon = partIn(said, "shows original");
  const beside = [...goingIn(line), ...(icon === null ? [] : [icon])];
  const places = placesIn(said, [...words, ...beside]);
  const besideSaid = slidingIn(bubble).filter((part) => part !== said);
  const slidesBeside = words.length === 0 ? null : slides.slidesFrom(bubble, besideSaid);
  return (now, crossings) => {
    slidesBeside?.(SLIDES);
    slideAll(slides, { was: places, is: slides.settledIn(said, [...now.map(({ element }) => element), ...beside]) });
    for (const crossing of crossings) {
      crosses(crossing, places, { line, said, slides });
    }
  };
}

export const goingIn = (line: HTMLElement): Iterable<HTMLElement> => line.querySelectorAll<HTMLElement>(".outgoing");

function slideAll(slides: BubbleSlides, { was: before, is: now }: { readonly was: Places; readonly is: Places }): void {
  let shift = 0;
  for (const [part, is] of now) {
    const was = before.get(part);
    if (was !== undefined && Math.abs(was.down - is.down) >= SAME_LINE) {
      COMES.plays(part, clearsFirst(), 1);
    } else {
      shift = was === undefined ? shift : was.left - is.left;
      slides.slideFrom(part, shift, SLIDES);
    }
  }
}

interface LineSaid extends SlidingLine {
  readonly said: HTMLElement;
}

function crosses({ gone, come }: Crossing, places: Places, { line, said, slides }: LineSaid): void {
  const left = apartBy({ gone, come }, places, { line, said, slides });
  const from = said.getBoundingClientRect().left;
  for (const { element, typed } of gone) {
    const place = places.get(element);
    if (place !== undefined) {
      const ghost = document.createElement("span");
      ghost.className = "outgoing";
      ghost.textContent = typed;
      ghost.style.left = `${place.left - left - from}px`;
      ghost.style.top = `${place.down}px`;
      ghost.style.lineHeight = `${place.high}px`;
      line.append(ghost);
      slides.slideFrom(ghost, left, SLIDES);
      GOES.plays(ghost, [{ opacity: 1 }, { opacity: 0 }], 1).addEventListener("finish", () => ghost.remove());
    }
  }
  for (const { element } of come.filter(({ typed }) => typed !== null)) {
    slides.slideFrom(element, left, SLIDES);
    COMES.plays(element, clearsFirst(), 1);
  }
}

function apartBy({ gone: [first], come: [next] }: Crossing, places: Places, { line, said }: LineSaid): number {
  const from = first === undefined ? undefined : places.get(first.element);
  const to = next === undefined ? undefined : placesIn(said, [next.element]).get(next.element);
  if (from === undefined || to === undefined || isShownFromTheRight(line.textContent)) {
    return 0;
  }
  return Math.abs(from.down - to.down) < SAME_LINE ? from.left - to.left : 0;
}
