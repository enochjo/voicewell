import { useEffect, useRef } from "react";

export function usePreparingRead(
  alreadyRead: boolean,
  onceRead: (then: () => void) => () => void,
  drawAgain: () => void,
): boolean {
  const read = useRef(alreadyRead);
  useEffect(
    () =>
      onceRead(() => {
        read.current = true;
        drawAgain();
      }),
    [onceRead, drawAgain],
  );
  return read.current;
}
