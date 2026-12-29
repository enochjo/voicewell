export function unlessRefused(failure: unknown): void {
  if (!(failure instanceof DOMException)) {
    throw failure;
  }
}
