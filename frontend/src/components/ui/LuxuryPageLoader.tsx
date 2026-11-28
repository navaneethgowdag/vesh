import React from 'react';
import { Shirt, Sparkles } from 'lucide-react';

interface WardrobeLoaderProps {
  title?: string;
  subtitle?: string;
  fullScreen?: boolean;
}

export const WardrobeLoader: React.FC<WardrobeLoaderProps> = ({
  title = 'TailorBird',
  subtitle = 'Curating your wardrobe...',
  fullScreen = false,
}) => {
  return (
    <div
      className={
        fullScreen
          ? 'min-h-screen bg-[#F3EEE8] dark:bg-[#1A151C] flex flex-col items-center justify-center p-6 text-center'
          : 'flex flex-col items-center justify-center py-16 px-4 text-center'
      }
    >
      {/* Closet Rod & Swaying Hanger + Garment Animation */}
      <div className="relative w-44 flex flex-col items-center mb-5">
        <div className="w-full h-1 rounded-full bg-gradient-to-r from-transparent via-[#B49B82] to-transparent" />
        <div className="animate-hanger-sway mt-0.5 flex flex-col items-center">
          {/* Hanger Hook & Bar SVG */}
          <svg
            width="56"
            height="34"
            viewBox="0 0 56 34"
            fill="none"
            className="text-[#743C49] dark:text-[#D5A6A0]"
            aria-hidden="true"
          >
            <path
              d="M28 2C28 2 31.5 2 31.5 5.5C31.5 8 28 9.2 28 11.5M28 11.5L6 26.5C4.5 27.5 5.2 29.8 7 29.8H49C50.8 29.8 51.5 27.5 50 26.5L28 11.5Z"
              stroke="currentColor"
              strokeWidth="2.2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
          <div className="-mt-1.5 w-12 h-12 rounded-[4px] bg-white dark:bg-[#241D27] border border-[#DCD4CC] dark:border-[#392F3E] shadow-soft flex items-center justify-center animate-garment-float">
            <Shirt className="w-6 h-6 text-[#29202B] dark:text-[#F3EEE8]" />
          </div>
        </div>
        <Sparkles className="w-4 h-4 text-[#B49B82] absolute right-6 top-3 animate-pulse" />
      </div>

      {/* Stitching Progress Bar */}
      <div className="w-40 h-1 rounded-full bg-[#DCD4CC] dark:bg-[#392F3E] overflow-hidden mb-4">
        <div className="h-full w-1/2 rounded-full bg-gradient-to-r from-[#743C49] via-[#B49B82] to-[#743C49] animate-stitch-slide" />
      </div>

      <h2 className="text-lg font-bold tracking-wide text-[#29202B] dark:text-[#F3EEE8] font-sans">
        {title}
      </h2>
      <p className="text-xs text-[#6D7068] dark:text-[#A89E9B] font-medium mt-1">
        {subtitle}
      </p>
    </div>
  );
};

export const LuxuryPageLoader: React.FC = () => {
  return <WardrobeLoader fullScreen title="TailorBird" subtitle="Curating Wardrobe & Intelligence..." />;
};
