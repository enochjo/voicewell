import { useEffect, useRef } from "react";
import { RISING, STANDING, type Whether, whether } from "../../look/hooks/looks";

export function useComingLater(): Whether {
  const comes = useRef(STANDING);
  useEffect(() => {
    comes.current = RISING;
  }, []);
  return comes.current;
}

export function useComingUnless(stands: boolean): Whether {
  const comes = useRef(whether(!stands));
  return comes.current;
}
