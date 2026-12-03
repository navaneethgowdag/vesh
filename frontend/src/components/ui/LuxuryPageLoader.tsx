import React from 'react';
import { cn } from '../../utils/cn';
import { TailorBirdMark } from '../brand/TailorBirdLogo';

interface AtelierSpinnerProps {
  size?: 'xs' | 'sm' | 'md' | 'lg';
  className?: string;
}

const SPINNER_PX: Record<NonNullable<AtelierSpinnerProps['size']>, number> = {
  xs: 14,
  sm: 16,
  md: 24,
  lg: 36,
};

/**
 * Custom tailored dual-arc thread spinner replacing generic Loader2/border spinners.
 */
export const AtelierSpinner: React.FC<AtelierSpinnerProps> = ({
  size = 'sm',
  className,
}) => {
  const px = SPINNER_PX[size];
  return (
    <svg
      width={px}
      height={px}
      viewBox="0 0 24 24"
      fill="none"
      className={cn('shrink-0 text-[#743C49] dark:text-[#D5A6A0]', className)}
      role="status"
      aria-label="Loading"
    >
      {/* Fine outer basting-stitch ring */}
      <circle
        cx="12"
        cy="12"
        r="9.5"
        stroke="currentColor"
        strokeOpacity="0.22"
        strokeWidth="1.6"
        strokeDasharray="2.2 2.8"
        className="animate-thread-spin-slow"
      />
      {/* Precision tapered silk arc */}
      <path
        d="M12 2.5A9.5 9.5 0 0 1 21.5 12"
        stroke="currentColor"
        strokeWidth="2.1"
        strokeLinecap="round"
        className="animate-thread-spin"
      />
      {px >= 24 && (
        <path
          d="M12 9.8L14.2 12L12 14.2L9.8 12L12 9.8Z"
          fill="currentColor"
          fillOpacity="0.8"
        />
      )}
    </svg>
  );
};

interface WardrobeLoaderProps {
  title?: string;
  subtitle?: string;
  fullScreen?: boolean;
}

/**
 * Bespoke Wardrobe Rail & Basting-Stitch Loader:
 * Replaces generic swaying Shirt + Sparkles AI placeholder with three
 * gliding tailored garment silhouettes along a closet rail.
 */
export const WardrobeLoader: React.FC<WardrobeLoaderProps> = ({
  title = 'TailorBird',
  subtitle = 'Preparing your wardrobe...',
  fullScreen = false,
}) => {
  return (
    <div
      className={
        fullScreen
          ? 'min-h-screen bg-[#F3EEE8] dark:bg-[#1A151C] flex flex-col items-center justify-center p-6 text-center'
          : 'flex flex-col items-center justify-center py-14 px-4 text-center'
      }
    >
      {/* Closeted Garment Carousel + Brass Rail */}
      <div className="relative w-52 flex flex-col items-center mb-5">
        {/* Horizontal closet rail */}
        <div className="w-full h-[2.5px] rounded-full bg-gradient-to-r from-transparent via-[#B49B82] to-transparent dark:via-[#8A735D]" />

        {/* Three hanging silhouette cards gliding gently in rhythm */}
        <div className="flex items-start justify-center gap-3 -mt-[1px]">
          {/* Silhouette 1: Coat */}
          <div className="flex flex-col items-center animate-rail-garment-1">
            <div className="w-[1.5px] h-2.5 bg-[#B49B82]" />
            <div className="w-10 h-12 rounded-[3px] bg-white dark:bg-[#241D27] border border-[#DCD4CC] dark:border-[#392F3E] shadow-soft-sm flex items-center justify-center">
              <svg width="20" height="22" viewBox="0 0 24 26" fill="none" className="text-[#6D7068] dark:text-[#A89E9B]">
                <path d="M9 4L12 6.5L15 4M9 4L4.5 7.5L6.5 14H8V22H16V14H17.5L19.5 7.5L15 4" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" strokeLinecap="round" />
              </svg>
            </div>
          </div>

          {/* Silhouette 2: Centerpiece Shirt + Tailor Tack */}
          <div className="flex flex-col items-center animate-rail-garment-2">
            <div className="w-[1.5px] h-3.5 bg-[#743C49] dark:bg-[#D5A6A0]" />
            <div className="w-12 h-14 rounded-[4px] bg-white dark:bg-[#241D27] border border-[#743C49]/40 dark:border-[#D5A6A0]/40 shadow-soft flex items-center justify-center">
              <TailorBirdMark size={26} variant="minimal" className="text-[#29202B] dark:text-[#F3EEE8]" />
            </div>
          </div>

          {/* Silhouette 3: Trousers */}
          <div className="flex flex-col items-center animate-rail-garment-3">
            <div className="w-[1.5px] h-2.5 bg-[#B49B82]" />
            <div className="w-10 h-12 rounded-[3px] bg-white dark:bg-[#241D27] border border-[#DCD4CC] dark:border-[#392F3E] shadow-soft-sm flex items-center justify-center">
              <svg width="18" height="22" viewBox="0 0 20 24" fill="none" className="text-[#6D7068] dark:text-[#A89E9B]">
                <path d="M5 4H15L16 20H11.8L10 11L8.2 20H4L5 4Z" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
              </svg>
            </div>
          </div>
        </div>
      </div>

      {/* Basting-Stitch Thread Track */}
      <svg
        width="160"
        height="8"
        viewBox="0 0 160 8"
        fill="none"
        className="mb-4 text-[#743C49] dark:text-[#D5A6A0]"
        aria-hidden="true"
      >
        <line
          x1="4"
          y1="4"
          x2="156"
          y2="4"
          stroke="currentColor"
          strokeOpacity="0.2"
          strokeWidth="2"
          strokeLinecap="round"
        />
        <line
          x1="4"
          y1="4"
          x2="156"
          y2="4"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeDasharray="10 14"
          className="animate-basting-stitch"
        />
      </svg>

      <h2 className="text-base sm:text-lg font-sans font-bold tracking-tight text-[#29202B] dark:text-[#F3EEE8]">
        {title}
      </h2>
      {subtitle && (
        <p className="text-xs text-[#6D7068] dark:text-[#A89E9B] font-medium mt-1 max-w-xs">
          {subtitle}
        </p>
      )}
    </div>
  );
};

interface GarmentSkeletonGridProps {
  count?: number;
}

export const GarmentSkeletonGrid: React.FC<GarmentSkeletonGridProps> = ({ count = 8 }) => (
  <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4 sm:gap-6">
    {Array.from({ length: count }).map((_, idx) => (
      <div
        key={idx}
        className="bg-white dark:bg-[#1F1922] rounded-[4px] border border-[#DCD4CC] dark:border-[#392F3E] overflow-hidden"
      >
        <div className="aspect-[3/4] atelier-shimmer bg-[#F3EEE8] dark:bg-[#241D27]" />
        <div className="p-3.5 space-y-2">
          <div className="h-2.5 w-1/3 rounded-[2px] atelier-shimmer bg-[#EAE3D8] dark:bg-[#2E2532]" />
          <div className="h-3.5 w-3/4 rounded-[2px] atelier-shimmer bg-[#EAE3D8] dark:bg-[#2E2532]" />
        </div>
      </div>
    ))}
  </div>
);

export const LuxuryPageLoader: React.FC = () => {
  return <WardrobeLoader fullScreen title="TailorBird" subtitle="Opening your wardrobe..." />;
};
