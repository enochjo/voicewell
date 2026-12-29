import { type RefObject, useLayoutEffect } from "react";
import { useLastDrawn } from "../../look/hooks/last_drawn";

export function useUntouched(field: RefObject<HTMLInputElement | null>, name: string | null): void {
  const was = useLastDrawn(name);
  useLayoutEffect(() => {
    if (field.current !== null && field.current.value === (was ?? "")) {
      field.current.value = name ?? "";
    }
  }, [field, name, was]);
}
