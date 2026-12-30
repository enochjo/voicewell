import { useState } from "react";

export function useAtFirst<Value>(now: Value): Value {
  const [first] = useState(() => now);
  return first;
}
