import { type RefObject, useLayoutEffect, useRef } from "react";

export function useUntouched(field: RefObject<HTMLInputElement | null>, name: string | null): void {
  const was = useRef(name);
  useLayoutEffect(() => {
    if (field.current !== null && field.current.value === (was.current ?? "")) {
      field.current.value = name ?? "";
    }
    was.current = name;
  }, [field, name]);
}
