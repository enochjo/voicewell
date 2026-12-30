import { tokenNumber } from "../look/token_values";

const TIGHT_UP_TO = 692;

const followers = new Set<() => void>();

export function followVisibleHeight(): void {
  const viewport = visualViewport;
  if (viewport === null) {
    return;
  }
  const page = document.documentElement;
  const followed = () => {
    page.style.setProperty("--visible-height", `${viewport.height * viewport.scale}px`);
    page.classList.toggle("tight", tokenNumber("--shortest-page") <= TIGHT_UP_TO);
    for (const then of followers) {
      then();
    }
  };
  followed();
  viewport.addEventListener("resize", followed);
}

export function whenVisibleHeightMoves(then: () => void): () => void {
  followers.add(then);
  return () => followers.delete(then);
}

export interface SizesWatched {
  readonly watch: (elements: readonly Element[]) => void;
  readonly stop: () => void;
}

export function sizesWatched(then: () => void): SizesWatched {
  const sized = new ResizeObserver(then);
  const watched = new Set<Element>();
  return {
    watch: (elements) => {
      const now = new Set(elements);
      for (const element of [...watched].filter((one) => !now.has(one))) {
        watched.delete(element);
        sized.unobserve(element);
      }
      for (const element of [...now].filter((one) => !watched.has(one))) {
        watched.add(element);
        sized.observe(element);
      }
    },
    stop: () => sized.disconnect(),
  };
}

export function whenResized(elements: readonly Element[], then: () => void): () => void {
  const sizes = sizesWatched(then);
  sizes.watch(elements);
  return sizes.stop;
}

export function whenMotionIsSwitched(then: () => void): () => void {
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  reduced.addEventListener("change", then);
  return () => reduced.removeEventListener("change", then);
}
