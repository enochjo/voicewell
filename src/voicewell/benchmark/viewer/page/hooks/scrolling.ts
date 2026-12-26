import { type RefObject, useEffect, useRef } from "react";
import type { ShownError } from "../run_shown";

export function useScrollToChosen(error: ShownError | null): RefObject<HTMLButtonElement | null> {
  const chosen = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const entry = chosen.current;
    const box = entry?.parentElement ?? null;
    if (error !== null && entry !== null && box !== null) {
      scrollTo({ entry, box });
    }
  }, [error]);
  return chosen;
}

export function useScrollToLit(selected: string | null): RefObject<HTMLDivElement | null> {
  const list = useRef<HTMLDivElement>(null);
  const scrolledFor = useRef<string | null>(null);
  useEffect(() => {
    const box = list.current;
    const entry = box?.querySelector<HTMLElement>("[data-lit]") ?? null;
    if (box === null || entry === null || scrolledFor.current === selected) {
      return;
    }
    scrolledFor.current = selected;
    scrollTo({ entry, box });
  });
  return list;
}

const SHARE_ABOVE_ENTRY = 0.25;

function scrollTo({ entry, box }: { readonly entry: HTMLElement; readonly box: HTMLElement }) {
  if (entry.offsetTop < box.scrollTop || entry.offsetTop + entry.offsetHeight > box.scrollTop + box.clientHeight) {
    box.scrollTop = entry.offsetTop - box.clientHeight * SHARE_ABOVE_ENTRY;
  }
}
