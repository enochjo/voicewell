import { type RefObject, useEffect, useRef } from "react";
import type { ShownError } from "../run_shown";

export function useScrollToChosen(error: ShownError | null): RefObject<HTMLButtonElement | null> {
  const chosen = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const entry = chosen.current;
    const box = entry?.parentElement ?? null;
    if (error !== null && entry !== null && box !== null) {
      scrollTo(box, entry);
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
    scrollTo(box, entry);
  });
  return list;
}

function scrollTo(list: HTMLElement, entry: HTMLElement) {
  if (entry.offsetTop < list.scrollTop || entry.offsetTop + entry.offsetHeight > list.scrollTop + list.clientHeight) {
    list.scrollTop = entry.offsetTop - list.clientHeight / 4;
  }
}
