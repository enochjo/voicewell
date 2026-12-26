import { useState } from "react";
import type { ShownError } from "../run_shown";

export function usePicked(
  error: ShownError | null,
  seek: (at: number) => void,
): {
  readonly picked: object | null;
  readonly selected: string | null;
  readonly select: (key: string, at: number) => void;
} {
  const [picked, setPicked] = useState<{ readonly key: string; readonly error: ShownError | null } | null>(null);
  return {
    picked,
    selected: picked?.error === error ? picked.key : null,
    select: (key, at) => {
      setPicked({ key, error });
      seek(at);
    },
  };
}
