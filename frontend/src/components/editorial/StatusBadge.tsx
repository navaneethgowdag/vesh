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
    oxblood: 'bg-[#52664A] text-white border-[#52664A]',
    aubergine: 'bg-[#20231F] text-white border-[#20231F] dark:bg-[#F2EFE9] dark:text-[#20231F] dark:border-[#F2EFE9]',
    rose: 'bg-[#78916C]/20 text-[#52664A] border-[#78916C] dark:bg-[#78916C]/10 dark:text-[#78916C]',
    camel: 'bg-[#52664A]/20 text-[#544131] border-[#52664A]/50 dark:bg-[#52664A]/10 dark:text-[#DFE2DB]',
    olive: 'bg-[#747970]/15 text-[#20231F] border-[#747970]/40 dark:bg-[#747970]/20 dark:text-[#DFE2DB]',
    neutral: 'bg-[#FFFFFF] text-[#20231F] border-[#DFE2DB] dark:bg-[#201E1B] dark:text-[#F2EFE9] dark:border-[#302E29]',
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
