import { useEffect, useState } from "react";

export function usePreparingRead(alreadyRead: boolean, onceRead: (then: () => void) => () => void): boolean {
  const [read, setRead] = useState(alreadyRead);
  useEffect(() => onceRead(() => setRead(true)), [onceRead]);
  return read;
}
