import { useSyncExternalStore } from 'react';
import { activity } from '../../services/activity';

export function ActivityBar({ signingOut, busy }: { signingOut: boolean; busy: boolean }) {
  const network = useSyncExternalStore(activity.subscribe, activity.busy, () => false);
  if (!network && !busy && !signingOut) return null;
  return (
    <div
      role="status"
      className={
        signingOut
          ? 'fixed inset-0 z-[99999] grid place-items-center bg-[#F5F1E8]/95 text-[#23483E] dark:bg-[#171A18]/95 dark:text-white'
          : 'pointer-events-none fixed inset-x-0 top-0 z-[99999]'
      }
    >
      <div className={signingOut ? 'w-52 text-center font-semibold' : 'w-full'}>
        {signingOut ? <p className="mb-3">Signing out…</p> : <span className="sr-only">Loading…</span>}
        <div className={'overflow-hidden h-1 bg-[#79A896]/30 ' + (signingOut ? '' : 'activity-delay')}>
          <div className="activity-stripe h-full bg-[#286552] dark:bg-[#EBD386]" />
        </div>
      </div>
    </div>
  );
}
