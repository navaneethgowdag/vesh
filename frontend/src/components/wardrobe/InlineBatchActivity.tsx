import React, { useEffect, useRef, useState } from 'react';
import {
  CheckCircle2,
  AlertCircle,
  ChevronDown,
  ChevronUp,
  Loader2,
  RefreshCw,
  Layers,
  X,
} from 'lucide-react';
import { api } from '../../services/api';
import { useApp } from '../../context/AppContext';
import {
  ACTIVE_BATCH_KEY,
  BATCH_STARTED_EVENT,
  BATCH_CLEARED_EVENT,
} from './BatchProgressDock';

interface InlineBatchActivityProps {
  onOpenPendingReview: () => void;
}

export const InlineBatchActivity: React.FC<InlineBatchActivityProps> = ({
  onOpenPendingReview,
}) => {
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
  const [items, setItems] = useState<any[]>([]);
  const [collapsed, setCollapsed] = useState(false);
  const [isRetrying, setIsRetrying] = useState(false);

  const lastCompletedRef = useRef<number>(0);

  useEffect(() => {
    const onStart = (ev: Event) => {
      const detail = (ev as CustomEvent<{ batchId?: string }>).detail;
      const id = detail?.batchId || sessionStorage.getItem(ACTIVE_BATCH_KEY);
      if (id) {
        lastCompletedRef.current = 0;
        setCollapsed(false);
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
        setItems(data.items || []);

        if (data.completedItems > lastCompletedRef.current) {
          lastCompletedRef.current = data.completedItems;
          refreshWardrobe();
        }

        const isTerminal = ['completed', 'partially_completed', 'failed', 'cancelled'].includes(data.status);
        if (isTerminal) {
          refreshWardrobe();
          if (data.status === 'completed') {
            timer = setTimeout(() => {
              if (active) {
                setBatchId(null);
                setStatus('idle');
              }
            }, 5000);
          }
        } else {
          timer = setTimeout(poll, 2000);
        }
      } catch (err: any) {
        if (!active) return;
        if (err?.status === 404) {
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
  }, [isAuthenticated, batchId, refreshWardrobe]);

  const handleRetryFailed = async () => {
    if (!batchId || isRetrying) return;
    setIsRetrying(true);
    try {
      const res = await api.clothing.retryBatchFailed(batchId);
      setStatus(res.status || 'processing');
      showToast('Retrying failed garments in background...', 'info');
    } catch (err: any) {
      showToast(err?.message || 'Retry failed.', 'info');
    } finally {
      setIsRetrying(false);
    }
  };

  const handleDismiss = () => {
    try {
      sessionStorage.removeItem(ACTIVE_BATCH_KEY);
    } catch {}
    window.dispatchEvent(new CustomEvent(BATCH_CLEARED_EVENT));
    setBatchId(null);
    setStatus('idle');
  };

  if (!isAuthenticated || !batchId || status === 'idle' || status === 'cancelled') {
    return null;
  }

  const processed = completedItems + failedItems;
  const remaining = Math.max(0, totalItems - processed);
  const isDone = ['completed', 'partially_completed', 'failed'].includes(status);
  const hasFailures = failedItems > 0;
  const failedList = items.filter((it) => it.status === 'failed');

  return (
    <section
      aria-label="Background upload activity"
      className="mb-6 rounded-[3px] bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] p-4 shadow-xs transition-all"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-9 h-9 rounded-[3px] bg-[#23483E]/10 dark:bg-[#79A896]/15 flex items-center justify-center shrink-0">
            {isDone ? (
              hasFailures ? (
                <AlertCircle className="w-4 h-4 text-[#B44D4D]" />
              ) : (
                <CheckCircle2 className="w-4 h-4 text-[#23483E] dark:text-[#79A896]" />
              )
            ) : (
              <Loader2 className="w-4 h-4 text-[#23483E] dark:text-[#79A896] animate-spin" />
            )}
          </div>
          <div className="min-w-0">
            <h3 className="text-sm font-sans font-semibold text-[#232923] dark:text-[#F5F1E8]">
              {isDone
                ? hasFailures
                  ? `Batch finished with ${failedItems} failed item${failedItems === 1 ? '' : 's'}`
                  : `Added ${completedItems} garment${completedItems === 1 ? '' : 's'} to Pending Review`
                : 'Adding to your wardrobe'}
            </h3>
            <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] mt-0.5">
              {isDone
                ? `${completedItems} of ${totalItems} garments ready for review.`
                : `${processed} of ${totalItems} garments processed · ${remaining} remaining${
                    currentName ? ` · Analyzing ${currentName}` : ''
                  }. You can continue browsing.`}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {completedItems > 0 && (
            <button
              type="button"
              onClick={onOpenPendingReview}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-[2px] bg-[#23483E] hover:bg-[#1A362E] text-white text-xs font-sans font-medium cursor-pointer"
            >
              <Layers className="w-3.5 h-3.5" />
              <span>Review Ready ({completedItems})</span>
            </button>
          )}
          {hasFailures && isDone && (
            <button
              type="button"
              disabled={isRetrying}
              onClick={handleRetryFailed}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-[2px] border border-[#DDD8CC] dark:border-[#343B36] text-xs font-sans font-medium text-[#232923] dark:text-[#F5F1E8] hover:bg-[#F5F1E8] dark:hover:bg-[#2A332D] disabled:opacity-50 cursor-pointer"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isRetrying ? 'animate-spin' : ''}`} />
              <span>Retry Failed</span>
            </button>
          )}
          <button
            type="button"
            onClick={() => setCollapsed((v) => !v)}
            className="p-1.5 rounded-[2px] text-[#656A63] hover:text-[#232923] dark:hover:text-[#F5F1E8] cursor-pointer"
            aria-label={collapsed ? 'Expand upload activity' : 'Collapse upload activity'}
          >
            {collapsed ? <ChevronDown className="w-4 h-4" /> : <ChevronUp className="w-4 h-4" />}
          </button>
          {isDone && (
            <button
              type="button"
              onClick={handleDismiss}
              className="p-1.5 rounded-[2px] text-[#656A63] hover:text-[#232923] dark:hover:text-[#F5F1E8] cursor-pointer"
              aria-label="Close upload activity"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>
      </div>

      {!collapsed && (
        <div className="mt-3 space-y-2.5">
          <div className="h-1.5 w-full bg-[#EFEAE0] dark:bg-[#2A332D] rounded-full overflow-hidden">
            {progress > 0 || isDone ? (
              <div
                className={`h-full transition-all duration-500 ${
                  hasFailures && isDone && completedItems === 0
                    ? 'bg-[#B44D4D]'
                    : 'bg-[#23483E] dark:bg-[#79A896]'
                }`}
                style={{ width: `${Math.min(100, Math.max(4, progress))}%` }}
              />
            ) : (
              <div className="h-full w-1/3 bg-[#23483E] dark:bg-[#79A896] animate-pulse rounded-full" />
            )}
          </div>

          {failedList.length > 0 && (
            <div className="rounded-[2px] bg-[#FDF2F2] dark:bg-[#331F1F] border border-[#B44D4D]/30 p-2.5 space-y-1">
              {failedList.map((f) => (
                <p key={f.clothing_id} className="text-[11px] text-[#8C2D2D] dark:text-[#F2B3B3]">
                  • {f.name}: {f.error || 'Analysis failed'}
                </p>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  );
};
