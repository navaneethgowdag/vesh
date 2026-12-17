/**
 * Intelligent route chunk prefetching.
 * - Prioritizes core authenticated pages: DailyFit, Wardrobe, WeeklyPlanner, SavedCollection.
 * - Respects Data Saver (`saveData`) and slow connections (`2g`/`slow-2g`).
 * - Never triggers API calls or AI generation.
 */

const prefetched = new Set<string>();

const ROUTE_LOADERS: Record<string, () => Promise<unknown>> = {
  '/daily-fit': () => import('../pages/DailyFit'),
  '/wardrobe': () => import('../pages/Wardrobe'),
  '/planner': () => import('../pages/WeeklyPlanner'),
  '/saved': () => import('../pages/SavedCollection'),
  '/vault': () => import('../pages/OccasionVault'),
  '/calendar': () => import('../pages/Calendar'),
  '/insights': () => import('../pages/WardrobeInsights'),
  '/ask-stylist': () => import('../pages/AskStylist'),
  '/shopping-discovery': () => import('../pages/ShoppingDiscovery'),
  '/account': () => import('../pages/MyAccount'),
};

function isSlowConnection(): boolean {
  const conn = (navigator as any)?.connection;
  if (!conn) return false;
  if (conn.saveData) return true;
  if (conn.effectiveType === '2g' || conn.effectiveType === 'slow-2g') return true;
  return false;
}

export function prefetchRoute(path: string): void {
  if (prefetched.has(path) || isSlowConnection()) return;
  const loader = ROUTE_LOADERS[path];
  if (!loader) return;
  prefetched.add(path);
  loader().catch(() => {
    prefetched.delete(path);
  });
}

export function schedulePriorityPrefetch(): () => void {
  if (isSlowConnection()) return () => {};

  const priority = ['/daily-fit', '/wardrobe', '/planner', '/saved'];
  let cancelled = false;

  const run = () => {
    if (cancelled) return;
    priority.forEach((p, idx) => {
      window.setTimeout(() => {
        if (!cancelled) prefetchRoute(p);
      }, idx * 300);
    });
  };

  if (typeof (window as any).requestIdleCallback === 'function') {
    const id = (window as any).requestIdleCallback(run, { timeout: 2500 });
    return () => {
      cancelled = true;
      (window as any).cancelIdleCallback?.(id);
    };
  }

  const timer = window.setTimeout(run, 1200);
  return () => {
    cancelled = true;
    window.clearTimeout(timer);
  };
}
