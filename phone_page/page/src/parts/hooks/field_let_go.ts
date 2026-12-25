import { type RefObject, useLayoutEffect } from "react";

export function useFieldLetGo(field: RefObject<HTMLInputElement | null>, done: boolean): void {
  useLayoutEffect(() => {
    if (done) {
      field.current?.blur();
    }
  }, [field, done]);
}
