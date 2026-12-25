import { type RefObject, useLayoutEffect } from "react";

export function useFieldReady(field: RefObject<HTMLInputElement | null>, open: boolean): void {
  useLayoutEffect(() => {
    if (open && field.current !== null) {
      field.current.value = "";
      field.current.focus({ preventScroll: true });
    }
  }, [field, open]);
}
