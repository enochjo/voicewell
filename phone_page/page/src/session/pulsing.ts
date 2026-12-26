import type { Timed } from "../look/hooks/looks";

export function pulsing(to: string, { plays }: Timed): (element: HTMLElement) => () => void {
  const pulse = [{ opacity: 1 }, { opacity: to }, { opacity: 1 }];
  return (element) => {
    const motion = plays(element, pulse, Number.POSITIVE_INFINITY);
    return () => motion.pause();
  };
}
