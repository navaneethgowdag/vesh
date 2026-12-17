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
    <div className={`mb-8 sm:mb-10 pb-6 border-b border-[#DDD8CC] dark:border-[#343B36] ${className}`}>
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-5">
        <div className="max-w-2xl">
          {eyebrow && (
            <span className="block text-xs font-medium tracking-wide text-[#23483E] dark:text-[#79A896] mb-1.5 select-none">
              {eyebrow}
            </span>
          )}
          <h1 className="type-page-title font-serif text-[#232923] dark:text-[#F5F1E8]">
            <span>{title}</span>
            {italicTitle && (
              <span className="italic font-normal font-serif text-[#23483E] dark:text-[#79A896] ml-2">
                {italicTitle}
              </span>
            )}
          </h1>
          {description && (
            <p className="mt-2 type-body-secondary text-[#656A63] dark:text-[#A3ABA5]">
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
