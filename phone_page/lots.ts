const LARGEST = 2_147_483_647;
const MULTIPLIER = 48_271;

export function lotsFrom(seed: number): () => number {
  let last = seed * MULTIPLIER;
  return () => {
    last = (last * MULTIPLIER) % LARGEST;
    return last / LARGEST;
  };
}
