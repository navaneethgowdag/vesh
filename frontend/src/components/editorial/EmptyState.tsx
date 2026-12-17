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
      className={`text-center py-16 sm:py-20 px-6 sm:px-8 bg-[#FFFFFF] dark:bg-[#1F2421] rounded-[4px] border border-[#DDD8CC] dark:border-[#343B36] ${className}`}
    >
      {icon && (
        <div className="w-12 h-12 mx-auto mb-4 rounded-[2px] bg-[#F5F1E8] dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] flex items-center justify-center text-[#23483E] dark:text-[#79A896]">
          {icon}
        </div>
      )}
      {eyebrow && (
        <span className="block text-[10px] font-sans font-semibold uppercase tracking-[0.2em] text-[#656A63] dark:text-[#A3ABA5] mb-2">
          {eyebrow}
        </span>
      )}
      <h3 className="text-2xl sm:text-3xl font-serif text-[#232923] dark:text-[#F5F1E8] tracking-tight">
        <span>{title}</span>
        {italicTitle && (
          <span className="italic font-serif font-normal text-[#23483E] dark:text-[#79A896] ml-1.5">
            {italicTitle}
          </span>
        )}
      </h3>
      <p className="text-sm text-[#656A63] dark:text-[#A3ABA5] mt-2 max-w-md mx-auto font-sans leading-relaxed">
        {description}
      </p>
      {action && <div className="mt-6 flex items-center justify-center gap-3">{action}</div>}
    </div>
  );
};
