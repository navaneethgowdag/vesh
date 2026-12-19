// Track actual requests after cache hits and duplicate calls have been excluded.
let pending = 0;
const listeners = new Set<() => void>();
export const activity = {
  subscribe(listener: () => void) {
    listeners.add(listener);
    return () => {
      listeners.delete(listener);
    };
  },
  busy: () => pending > 0,
  async track<T>(task: Promise<T>): Promise<T> {
    if (++pending === 1) listeners.forEach((notify) => notify());
    try {
      return await task;
    } finally {
      if (--pending === 0) listeners.forEach((notify) => notify());
    }
  },
};
