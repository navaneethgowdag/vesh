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
    default: 'bg-[#FFFFFF] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36]',
    subtle: 'bg-[#EFEAE0]/60 dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36]',
    elevated: 'bg-[#FFFFFF] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] shadow-subtle',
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
