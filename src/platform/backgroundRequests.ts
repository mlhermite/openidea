/** Always blocked in this fork: it connects only for what the user opened or started. */
export function backgroundRequestsBlocked(): boolean {
  return true;
}

/** The answer never changes, so `listener` is never called. */
export function onBackgroundRequestsChange(_listener: () => void): () => void {
  return () => {};
}
