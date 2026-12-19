import { WardrobeLoader } from './LuxuryPageLoader';
import { useSyncExternalStore } from 'react';
import { activity } from '../../services/activity';

export function ActivityBar({ signingOut, busy }: { signingOut: boolean; busy: boolean }) {
  const network = useSyncExternalStore(activity.subscribe, activity.busy, () => false);
  if (signingOut)
    return (
      <div className="fixed inset-0 z-[99999] bg-[#F5F1E8] dark:bg-[#171A18]" role="status">
        <WardrobeLoader fullScreen title="Signing out…" subtitle="Closing your TailorBird session" />
      </div>
    );
  if (!network && !busy) return null;
  return (
    <div role="status" className="activity-delay pointer-events-none fixed inset-x-0 top-0 z-[99999]">
      <span className="sr-only">Loading…</span>
      <div className="thread-track">
        <div className="thread-stitch" />
      </div>
    </div>
  );
}
