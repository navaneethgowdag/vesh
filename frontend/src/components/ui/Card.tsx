import React from 'react';
import { cn } from '../../utils/cn';

export interface CardProps extends React.HTMLAttributes<HTMLDivElement> {
  children: React.ReactNode;
  className?: string;
  variant?: 'default' | 'subtle' | 'elevated';
}

export const Card: React.FC<CardProps> = ({
  children,
  className,
  variant = 'default',
  ...props
}) => {
  const variantStyles = {
    default: 'bg-[#FFFFFF] dark:bg-[#201E1B] border border-[#DFE2DB] dark:border-[#302E29]',
    subtle: 'bg-[#EAECE7]/60 dark:bg-[#171614] border border-[#DFE2DB] dark:border-[#302E29]',
    elevated: 'bg-[#FFFFFF] dark:bg-[#201E1B] border border-[#DFE2DB] dark:border-[#302E29] shadow-subtle',
  };

  return (
    <div
      className={cn(
        'rounded-[4px] transition-all duration-150',
        variantStyles[variant],
        className
      )}
      {...props}
    >
      {children}
    </div>
  );
};
