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
    for (const endMoved of followers) {
      endMoved();
    }
  };
  followed();
  viewport.addEventListener("resize", followed);
}

export function whenItsEndMoves(elements: readonly HTMLElement[], then: () => void): () => void {
  const stopHearing = whenResized(elements, then);
  followers.add(then);
  return () => {
    stopHearing();
    followers.delete(then);
  };
}

export function whenResized(elements: readonly Element[], then: () => void): () => void {
  const sized = new ResizeObserver(then);
  for (const element of elements) {
    sized.observe(element);
  }
  return () => sized.disconnect();
}

export function whenMotionIsSwitched(then: () => void): () => void {
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  reduced.addEventListener("change", then);
  return () => reduced.removeEventListener("change", then);
}
