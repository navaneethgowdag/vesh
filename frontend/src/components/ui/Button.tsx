import React, { ButtonHTMLAttributes, ReactNode } from 'react';
import { cn } from '../../utils/cn';
import { AtelierSpinner } from './LuxuryPageLoader';

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'outline' | 'ghost' | 'danger' | 'champagne';
  size?: 'sm' | 'md' | 'lg' | 'icon';
  children?: ReactNode;
  icon?: ReactNode;
  isLoading?: boolean;
  loadingText?: string;
}

export const Button: React.FC<ButtonProps> = ({
  variant = 'primary',
  size = 'md',
  children,
  icon,
  isLoading = false,
  loadingText,
  className,
  disabled,
  ...props
}) => {
  const baseClasses =
    'inline-flex items-center justify-center font-sans font-medium transition-all duration-150 active:scale-[0.98] disabled:opacity-40 disabled:pointer-events-none disabled:active:scale-100 rounded-[3px] tracking-normal select-none focus:outline-none focus-visible:ring-2 focus-visible:ring-[#626B54] dark:focus-visible:ring-[#8C967B] focus-visible:ring-offset-1 cursor-pointer';

  const variants = {
    primary:
      'bg-[#222321] hover:bg-[#353733] dark:bg-[#F2EFE9] dark:hover:bg-[#E2DFD7] text-[#F7F6F2] dark:text-[#222321] font-medium border border-transparent shadow-xs',
    champagne:
      'bg-[#626B54] hover:bg-[#525A46] dark:bg-[#8C967B] dark:hover:bg-[#7A846A] text-[#FFFFFF] dark:text-[#171614] font-medium border border-transparent shadow-xs',
    secondary:
      'bg-[#FFFFFF] hover:bg-[#EDEBE6] dark:bg-[#201E1B] dark:hover:bg-[#2A2824] text-[#222321] dark:text-[#F2EFE9] border border-[#DEDDD7] dark:border-[#302E29] font-medium',
    outline:
      'border border-[#DEDDD7] dark:border-[#302E29] text-[#222321] dark:text-[#F2EFE9] hover:bg-[#EDEBE6]/70 dark:hover:bg-[#201E1B] font-medium',
    ghost:
      'text-[#73736D] dark:text-[#A3A098] hover:text-[#222321] dark:hover:text-[#F2EFE9] hover:bg-[#EDEBE6]/60 dark:hover:bg-[#201E1B]/60 font-medium',
    danger:
      'bg-[#713D46] text-white hover:bg-[#5D3139] border border-transparent font-medium shadow-xs',
  };

  const sizes = {
    sm: 'text-xs min-h-[34px] px-3 py-1.5 gap-1.5 rounded-[2px]',
    md: 'text-sm min-h-[42px] px-4 py-2 gap-2 rounded-[3px]',
    lg: 'text-base min-h-[46px] px-6 py-2.5 gap-2.5 font-medium rounded-[3px]',
    icon: 'min-h-[40px] min-w-[40px] p-2 rounded-[3px]',
  };

  const isDisabled = disabled || isLoading;

  return (
    <button
      className={cn(baseClasses, variants[variant], sizes[size], className)}
      disabled={isDisabled}
      aria-busy={isLoading}
      {...props}
    >
      {isLoading ? (
        <AtelierSpinner size="xs" className="text-current" />
      ) : (
        icon && <span className="flex-shrink-0">{icon}</span>
      )}
      {isLoading && loadingText ? (
        <span>{loadingText}</span>
      ) : (
        children && <span>{children}</span>
      )}
    </button>
  );
};
