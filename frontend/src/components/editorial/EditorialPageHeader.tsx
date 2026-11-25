import React, { ReactNode } from 'react';

interface EditorialPageHeaderProps {
  eyebrow?: string;
  title: string;
  italicTitle?: string;
  description?: string;
  actions?: ReactNode;
  meta?: ReactNode;
  className?: string;
}

export const EditorialPageHeader: React.FC<EditorialPageHeaderProps> = ({
  eyebrow,
  title,
  italicTitle,
  description,
  actions,
  meta,
  className = '',
}) => {
  return (
    <div className={`mb-8 sm:mb-10 pb-6 border-b border-[#DCD4CC] dark:border-[#392F3E] ${className}`}>
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-5">
        <div className="max-w-2xl">
          {eyebrow && (
            <span className="block type-label tracking-[0.12em] text-[#743C49] dark:text-[#D5A6A0] mb-2 select-none">
              {eyebrow}
            </span>
          )}
          <h1 className="type-page-title font-serif text-[#29202B] dark:text-[#F3EEE8]">
            <span>{title}</span>
            {italicTitle && (
              <span className="italic font-normal font-serif text-[#743C49] dark:text-[#D5A6A0] ml-2">
                {italicTitle}
              </span>
            )}
          </h1>
          {description && (
            <p className="mt-2 type-body-secondary text-[#59554E] dark:text-[#C8BFB3]">
              {description}
            </p>
          )}
          {meta && <div className="mt-3 flex items-center gap-3">{meta}</div>}
        </div>

        {actions && (
          <div className="flex items-center gap-2.5 flex-wrap flex-shrink-0">
            {actions}
          </div>
        )}
      </div>
    </div>
  );
};
