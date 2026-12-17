import React, { ReactNode } from 'react';

export type StatusVariant =
  | 'oxblood'
  | 'aubergine'
  | 'rose'
  | 'camel'
  | 'olive'
  | 'neutral'
  | 'amber'
  | 'emerald'
  | 'roseAlert';

interface StatusBadgeProps {
  label: string;
  variant?: StatusVariant;
  icon?: ReactNode;
  size?: 'sm' | 'md';
  className?: string;
}

export const StatusBadge: React.FC<StatusBadgeProps> = ({
  label,
  variant = 'neutral',
  icon,
  size = 'sm',
  className = '',
}) => {
  const variantStyles: Record<StatusVariant, string> = {
    oxblood: 'bg-[#23483E] text-white border-[#23483E]',
    aubergine: 'bg-[#232923] text-white border-[#232923] dark:bg-[#F5F1E8] dark:text-[#232923] dark:border-[#F5F1E8]',
    rose: 'bg-[#79A896]/20 text-[#23483E] border-[#79A896] dark:bg-[#79A896]/10 dark:text-[#79A896]',
    camel: 'bg-[#23483E]/20 text-[#544131] border-[#23483E]/50 dark:bg-[#23483E]/10 dark:text-[#DDD8CC]',
    olive: 'bg-[#656A63]/15 text-[#232923] border-[#656A63]/40 dark:bg-[#656A63]/20 dark:text-[#DDD8CC]',
    neutral: 'bg-[#FFFFFF] text-[#232923] border-[#DDD8CC] dark:bg-[#1F2421] dark:text-[#F5F1E8] dark:border-[#343B36]',
    amber: 'bg-amber-900/15 text-amber-900 border-amber-500/40 dark:bg-amber-900/30 dark:text-amber-200 dark:border-amber-700/50',
    emerald: 'bg-emerald-900/15 text-emerald-900 border-emerald-600/40 dark:bg-emerald-900/30 dark:text-emerald-200 dark:border-emerald-700/50',
    roseAlert: 'bg-rose-900/15 text-rose-900 border-rose-500/40 dark:bg-rose-900/30 dark:text-rose-200 dark:border-rose-700/50',
  };

  const sizeStyles = {
    sm: 'text-[10px] px-2 py-0.5 tracking-[0.08em]',
    md: 'text-xs px-2.5 py-1 tracking-[0.06em]',
  };

  return (
    <span
      className={`inline-flex items-center gap-1.5 font-sans font-medium uppercase rounded-[2px] border ${variantStyles[variant]} ${sizeStyles[size]} ${className}`}
    >
      {icon && <span className="flex-shrink-0">{icon}</span>}
      <span>{label}</span>
    </span>
  );
};
