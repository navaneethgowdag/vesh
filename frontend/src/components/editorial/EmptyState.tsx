import React, { ReactNode } from 'react';

interface EmptyStateProps {
  eyebrow?: string;
  title: string;
  italicTitle?: string;
  description: string;
  icon?: ReactNode;
  action?: ReactNode;
  className?: string;
}

export const EmptyState: React.FC<EmptyStateProps> = ({
  eyebrow,
  title,
  italicTitle,
  description,
  icon,
  action,
  className = '',
}) => {
  return (
    <div
      className={`text-center py-16 sm:py-20 px-6 sm:px-8 bg-[#FFFFFF] dark:bg-[#201E1B] rounded-[4px] border border-[#DEDDD7] dark:border-[#302E29] ${className}`}
    >
      {icon && (
        <div className="w-12 h-12 mx-auto mb-4 rounded-[2px] bg-[#F2EFE9] dark:bg-[#171614] border border-[#DEDDD7] dark:border-[#302E29] flex items-center justify-center text-[#713D46] dark:text-[#B3747D]">
          {icon}
        </div>
      )}
      {eyebrow && (
        <span className="block text-[10px] font-sans font-semibold uppercase tracking-[0.2em] text-[#73736D] dark:text-[#A3A098] mb-2">
          {eyebrow}
        </span>
      )}
      <h3 className="text-2xl sm:text-3xl font-serif text-[#222321] dark:text-[#F2EFE9] tracking-tight">
        <span>{title}</span>
        {italicTitle && (
          <span className="italic font-serif font-normal text-[#713D46] dark:text-[#B3747D] ml-1.5">
            {italicTitle}
          </span>
        )}
      </h3>
      <p className="text-sm text-[#73736D] dark:text-[#A3A098] mt-2 max-w-md mx-auto font-sans leading-relaxed">
        {description}
      </p>
      {action && <div className="mt-6 flex items-center justify-center gap-3">{action}</div>}
    </div>
  );
};
