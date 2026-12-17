import React, { ReactNode } from 'react';

interface EditorialSectionHeaderProps {
  eyebrow?: string;
  title: string;
  italicTitle?: string;
  count?: number | string;
  action?: ReactNode;
  className?: string;
}

export const EditorialSectionHeader: React.FC<EditorialSectionHeaderProps> = ({
  eyebrow,
  title,
  italicTitle,
  count,
  action,
  className = '',
}) => {
  return (
    <div className={`flex items-baseline justify-between gap-4 mb-4 pb-2 border-b border-[#DEDDD7]/60 dark:border-[#302E29]/60 ${className}`}>
      <div>
        {eyebrow && (
          <span className="block type-label tracking-[0.1em] text-[#59554E] dark:text-[#C8BFB3] mb-1">
            {eyebrow}
          </span>
        )}
        <div className="flex items-baseline gap-2.5">
          <h2 className="type-section-heading font-serif text-[#222321] dark:text-[#F2EFE9]">
            <span>{title}</span>
            {italicTitle && (
              <span className="italic font-serif font-normal text-[#713D46] dark:text-[#B3747D] ml-1.5">
                {italicTitle}
              </span>
            )}
          </h2>
          {count !== undefined && (
            <span className="type-metric font-semibold text-[#59554E] dark:text-[#C8BFB3]">
              [{count}]
            </span>
          )}
        </div>
      </div>

      {action && <div className="flex-shrink-0">{action}</div>}
    </div>
  );
};
