import { type RefObject, useLayoutEffect } from "react";

export function useFieldReady(field: RefObject<HTMLInputElement | null>): void {
  useLayoutEffect(() => field.current?.focus({ preventScroll: true }), [field]);
}
