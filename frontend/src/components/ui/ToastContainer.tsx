import React from 'react';
import { CheckCircle2, Heart, Bookmark, Info, AlertCircle, X } from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { cn } from '../../utils/cn';

export const ToastContainer: React.FC = () => {
  const { toasts, dismissToast } = useApp();

  if (toasts.length === 0) return null;

  return (
    <div
      className="fixed bottom-20 md:bottom-6 right-4 sm:right-6 z-50 flex flex-col gap-2 max-w-sm pointer-events-none"
      role="region"
      aria-live="polite"
      aria-label="Notifications"
    >
      {toasts.map((toast) => {
        const isHeart = toast.type === 'heart';
        const isSave = toast.type === 'save';
        const isSuccess = toast.type === 'success';
        const isError = toast.type === 'error';

        return (
          <div
            key={toast.id}
            className={cn(
              'pointer-events-auto flex items-center gap-3 px-4 py-3 rounded-lg shadow-lg border text-sm backdrop-blur-md transition-all animate-toast-enter',
              isHeart && 'bg-white dark:bg-[#241D27] border-[#DCD4CC] dark:border-[#392F3E] text-[#29202B] dark:text-[#F3EEE8]',
              isSave && 'bg-white dark:bg-[#241D27] border-[#DCD4CC] dark:border-[#392F3E] text-[#29202B] dark:text-[#F3EEE8]',
              isSuccess && 'bg-[#29202B] dark:bg-[#F3EEE8] text-white dark:text-[#29202B] border-[#392F3E] dark:border-[#DCD4CC]',
              isError && 'bg-rose-50 dark:bg-rose-950/80 border-rose-200 dark:border-rose-800 text-rose-900 dark:text-rose-100',
              toast.type === 'info' && 'bg-white dark:bg-[#241D27] border-[#DCD4CC] dark:border-[#392F3E] text-[#29202B] dark:text-[#F3EEE8]'
            )}
          >
            {isHeart && <Heart className="w-4 h-4 text-rose-500 fill-rose-500 flex-shrink-0" />}
            {isSave && <Bookmark className="w-4 h-4 text-[#743C49] dark:text-[#D5A6A0] fill-current flex-shrink-0" />}
            {isSuccess && <CheckCircle2 className="w-4 h-4 text-emerald-400 dark:text-emerald-600 flex-shrink-0" />}
            {isError && <AlertCircle className="w-4 h-4 text-rose-500 flex-shrink-0" />}
            {toast.type === 'info' && <Info className="w-4 h-4 text-[#743C49] dark:text-[#D5A6A0] flex-shrink-0" />}

            <span className="flex-1 font-medium text-xs sm:text-sm">{toast.message}</span>

            <button
              onClick={() => dismissToast(toast.id)}
              className="opacity-60 hover:opacity-100 p-1 min-w-[32px] min-h-[32px] flex items-center justify-center rounded-md hover:bg-black/5 dark:hover:bg-white/10 transition-colors cursor-pointer"
              aria-label="Dismiss notification"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
};
