import React, { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { CheckCircle2, Layers, Loader2, X, AlertCircle } from 'lucide-react';
import { api } from '../../services/api';
import { useApp } from '../../context/AppContext';

export const ACTIVE_BATCH_KEY = 'tailorbird_active_batch_id';
export const BATCH_STARTED_EVENT = 'tailorbird:batch-started';
export const BATCH_CLEARED_EVENT = 'tailorbird:batch-cleared';

export const BatchProgressDock: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { refreshWardrobe, showToast, isAuthenticated } = useApp();

  const [batchId, setBatchId] = useState<string | null>(() => {
    try {
      return sessionStorage.getItem(ACTIVE_BATCH_KEY);
    } catch {
      return null;
    }
  });
  const [status, setStatus] = useState<string>('idle');
  const [totalItems, setTotalItems] = useState(0);
  const [completedItems, setCompletedItems] = useState(0);
  const [failedItems, setFailedItems] = useState(0);
  const [progress, setProgress] = useState(0);
  const [currentName, setCurrentName] = useState<string | null>(null);
  const [dismissed, setDismissed] = useState(false);

  const lastCompletedRef = useRef<number>(0);
  const notifiedRef = useRef<string | null>(null);

  useEffect(() => {
    const onStart = (ev: Event) => {
      const detail = (ev as CustomEvent<{ batchId?: string }>).detail;
      const id = detail?.batchId || sessionStorage.getItem(ACTIVE_BATCH_KEY);
      if (id) {
        lastCompletedRef.current = 0;
        notifiedRef.current = null;
        setDismissed(false);
        setStatus('processing');
        setBatchId(id);
      }
    };
    const onClear = () => {
      setBatchId(null);
      setStatus('idle');
    };
    window.addEventListener(BATCH_STARTED_EVENT, onStart);
    window.addEventListener(BATCH_CLEARED_EVENT, onClear);
    return () => {
      window.removeEventListener(BATCH_STARTED_EVENT, onStart);
      window.removeEventListener(BATCH_CLEARED_EVENT, onClear);
    };
  }, []);

  useEffect(() => {
    if (!isAuthenticated || !batchId) return;

    let active = true;
    let timer: ReturnType<typeof setTimeout> | null = null;

    const poll = async () => {
      try {
        const data = await api.clothing.getBatchStatus(batchId);
        if (!active) return;

        setStatus(data.status);
        setTotalItems(data.totalItems);
        setCompletedItems(data.completedItems);
        setFailedItems(data.failedItems);
        setProgress(data.progressPercentage);
        setCurrentName(data.currentProcessingItem?.name || null);

        // Immediately refresh wardrobe whenever new items complete so no manual refresh is needed
        if (data.completedItems > lastCompletedRef.current) {
          lastCompletedRef.current = data.completedItems;
          refreshWardrobe();
        }

        const isTerminal = ['completed', 'partially_completed', 'failed', 'cancelled'].includes(data.status);
        if (isTerminal) {
          refreshWardrobe();
          try {
            sessionStorage.removeItem(ACTIVE_BATCH_KEY);
          } catch {}

          if (notifiedRef.current !== batchId && data.status !== 'cancelled') {
            notifiedRef.current = batchId;
            if (data.status === 'completed') {
              showToast(
                `Batch upload complete! ${data.completedItems} item${data.completedItems === 1 ? '' : 's'} added to Pending Review.`,
                'success'
              );
            } else if (data.status === 'partially_completed') {
              showToast(
                `Batch upload finished: ${data.completedItems} ready, ${data.failedItems} failed.`,
                'info'
              );
            } else if (data.status === 'failed') {
              showToast('Batch upload failed. Open Batch Upload to retry.', 'error');
            }
          }

          // Auto-dismiss the dock shortly after completion
          timer = setTimeout(() => {
            if (active) {
              setBatchId(null);
              setStatus('idle');
            }
          }, 7000);
        } else {
          timer = setTimeout(poll, 2000);
        }
      } catch (err: any) {
        if (!active) return;
        if (err?.status === 404) {
          try {
            sessionStorage.removeItem(ACTIVE_BATCH_KEY);
          } catch {}
          setBatchId(null);
          setStatus('idle');
        } else {
          timer = setTimeout(poll, 3000);
        }
      }
    };

    poll();
    return () => {
      active = false;
      if (timer) clearTimeout(timer);
    };
  }, [isAuthenticated, batchId, refreshWardrobe, showToast]);

  if (!isAuthenticated || !batchId || dismissed || status === 'idle' || status === 'cancelled' || location.pathname === '/wardrobe') {
    return null;
  }

  const isDone = ['completed', 'partially_completed', 'failed'].includes(status);

  return (
    <div className="fixed bottom-20 lg:bottom-6 right-4 sm:right-6 z-40 w-[300px] sm:w-[330px] rounded-[4px] bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] shadow-xl p-3.5 animate-in fade-in slide-in-from-bottom-3 duration-200">
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <div className="w-8 h-8 rounded-[3px] bg-[#23483E]/10 dark:bg-[#79A896]/15 flex items-center justify-center shrink-0">
            {isDone ? (
              status === 'failed' ? (
                <AlertCircle className="w-4 h-4 text-[#B44D4D]" />
              ) : (
                <CheckCircle2 className="w-4 h-4 text-[#23483E] dark:text-[#79A896]" />
              )
            ) : (
              <Loader2 className="w-4 h-4 text-[#23483E] dark:text-[#79A896] animate-spin" />
            )}
          </div>
          <div className="min-w-0">
            <p className="text-xs font-sans font-semibold text-[#232923] dark:text-[#F5F1E8] truncate">
              {isDone
                ? status === 'failed'
                  ? 'Batch upload failed'
                  : `Batch complete (${completedItems}/${totalItems})`
                : `Extracting batch (${completedItems}/${totalItems})`}
            </p>
            <p className="text-[11px] text-[#656A63] dark:text-[#A3ABA5] truncate">
              {isDone
                ? failedItems > 0
                  ? `${failedItems} failed · click to review`
                  : 'Items loaded into your wardrobe'
                : currentName
                  ? `Analyzing ${currentName}...`
                  : 'Processing garments in background...'}
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setDismissed(true)}
          className="p-1 text-[#656A63] hover:text-[#232923] dark:hover:text-[#F5F1E8] cursor-pointer"
          aria-label="Dismiss batch progress"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      </div>

      {/* Animated Progress Bar */}
      <div className="mt-2.5 h-1.5 w-full bg-[#EFEAE0] dark:bg-[#2A332D] rounded-full overflow-hidden">
        <div
          className={`h-full transition-all duration-500 ${
            status === 'failed' ? 'bg-[#B44D4D]' : 'bg-[#23483E] dark:bg-[#79A896]'
          } ${!isDone ? 'animate-pulse' : ''}`}
          style={{ width: `${Math.max(8, progress)}%` }}
        />
      </div>

      <div className="mt-2.5 flex items-center justify-between">
        <span className="text-[10px] font-mono text-[#656A63] dark:text-[#A3ABA5]">
          {progress}%
        </span>
        <button
          type="button"
          onClick={() => navigate('/wardrobe?tab=pending')}
          className="inline-flex items-center gap-1 text-[11px] font-sans font-semibold text-[#23483E] dark:text-[#79A896] hover:underline cursor-pointer"
        >
          <Layers className="w-3 h-3" />
          <span>{isDone ? 'Review Items' : 'View in Wardrobe'}</span>
        </button>
      </div>
    </div>
  );
};
