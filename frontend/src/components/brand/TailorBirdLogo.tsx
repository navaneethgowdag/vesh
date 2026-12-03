import React from 'react';
import { cn } from '../../utils/cn';

interface TailorBirdMarkProps {
  className?: string;
  size?: number;
  variant?: 'badge' | 'minimal' | 'dark' | 'light';
}

/**
 * TailorBird bespoke vector mark:
 * Combines a sculpted hanger hook, notched lapel wings (swift silhouette),
 * and a vertical tailor's seam + diamond tack stitch.
 */
export const TailorBirdMark: React.FC<TailorBirdMarkProps> = ({
  className,
  size = 34,
  variant = 'badge',
}) => {
  if (variant === 'minimal') {
    return (
      <svg
        width={size}
        height={size}
        viewBox="0 0 40 40"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className={cn('shrink-0', className)}
        aria-hidden="true"
      >
        {/* Sculpted hanger hook */}
        <path
          d="M20 7.5C20 5.4 22.8 4.8 23.6 6.7C24.2 8.2 21.8 9.5 20 10.8V12.5"
          stroke="currentColor"
          strokeWidth="2.1"
          strokeLinecap="round"
        />
        {/* Folded collar lapels / swift wings */}
        <path
          d="M20 12.2L8.5 21.8L13.6 23.2L20 17L26.4 23.2L31.5 21.8L20 12.2Z"
          fill="currentColor"
        />
        {/* Vertical basting stitch seam */}
        <path
          d="M20 19.5V28.5"
          stroke="currentColor"
          strokeWidth="1.9"
          strokeLinecap="round"
        />
        {/* Oxblood / Rose tailor's diamond tack */}
        <path
          d="M20 29.8L22.6 32.4L20 35L17.4 32.4L20 29.8Z"
          className="fill-[#743C49] dark:fill-[#D5A6A0]"
        />
      </svg>
    );
  }

  const badgeColors =
    variant === 'dark'
      ? 'bg-[#29202B] text-[#F3EEE8] border-[#392F3E]'
      : variant === 'light'
      ? 'bg-[#F3EEE8] text-[#29202B] border-[#DCD4CC]'
      : 'bg-[#29202B] dark:bg-[#F3EEE8] text-[#F3EEE8] dark:text-[#29202B] border-[#29202B] dark:border-[#E2D9CE]';

  return (
    <span
      style={{ width: size, height: size }}
      className={cn(
        'inline-flex items-center justify-center rounded-[7px] border shadow-xs shrink-0 transition-transform duration-200',
        badgeColors,
        className
      )}
      aria-hidden="true"
    >
      <svg
        width={Math.round(size * 0.72)}
        height={Math.round(size * 0.72)}
        viewBox="0 0 40 40"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
      >
        <path
          d="M20 7.2C20 5.1 22.9 4.5 23.7 6.5C24.3 8 21.8 9.4 20 10.7V12.5"
          stroke="currentColor"
          strokeWidth="2.3"
          strokeLinecap="round"
        />
        <path
          d="M20 12.2L8.2 21.9L13.5 23.4L20 17.1L26.5 23.4L31.8 21.9L20 12.2Z"
          fill="currentColor"
        />
        <path
          d="M20 19.8V28.2"
          stroke="currentColor"
          strokeWidth="2.1"
          strokeLinecap="round"
        />
        <path
          d="M20 29.8L22.8 32.6L20 35.4L17.2 32.6L20 29.8Z"
          className={
            variant === 'dark'
              ? 'fill-[#D5A6A0]'
              : variant === 'light'
              ? 'fill-[#743C49]'
              : 'fill-[#D5A6A0] dark:fill-[#743C49]'
          }
        />
      </svg>
    </span>
  );
};

interface TailorBirdLogoProps {
  onClick?: () => void;
  size?: 'sm' | 'md' | 'lg';
  subtitle?: string;
  className?: string;
  markVariant?: 'badge' | 'minimal' | 'dark' | 'light';
}

export const TailorBirdLogo: React.FC<TailorBirdLogoProps> = ({
  onClick,
  size = 'md',
  subtitle,
  className,
  markVariant = 'badge',
}) => {
  const iconSize = size === 'sm' ? 30 : size === 'lg' ? 40 : 34;
  const wordmarkClass =
    size === 'sm'
      ? 'text-[17px]'
      : size === 'lg'
      ? 'text-[22px]'
      : 'text-[19px]';

  const content = (
    <div className={cn('inline-flex items-center gap-2.5 select-none group', className)}>
      <TailorBirdMark
        size={iconSize}
        variant={markVariant}
        className={onClick ? 'group-hover:scale-[1.03]' : undefined}
      />
      <div className="leading-none">
        <span
          className={cn(
            'font-sans font-extrabold tracking-[-0.025em] text-[#29202B] dark:text-[#F3EEE8] inline-flex items-baseline',
            wordmarkClass
          )}
        >
          <span>Tailor</span>
          <span className="font-semibold text-[#743C49] dark:text-[#D5A6A0]">Bird</span>
        </span>
        {subtitle && (
          <p className="text-[10px] font-sans font-semibold uppercase tracking-[0.14em] text-[#6D7068] dark:text-[#A89E9B] mt-1">
            {subtitle}
          </p>
        )}
      </div>
    </div>
  );

  if (!onClick) return content;

  return (
    <button
      type="button"
      onClick={onClick}
      className="text-left focus:outline-none cursor-pointer"
      aria-label="TailorBird Home"
    >
      {content}
    </button>
  );
};
