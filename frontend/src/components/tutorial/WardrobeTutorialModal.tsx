import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Shirt,
  SunMedium,
  CalendarDays,
  RotateCcw,
  ChevronRight,
  ChevronLeft,
  X,
  CheckCircle2,
} from 'lucide-react';
import { cn } from '../../utils/cn';
import { TailorBirdMark } from '../brand/TailorBirdLogo';

export const TUTORIAL_STORAGE_KEY = 'tailorbird:tutorial_completed';
export const TUTORIAL_OPEN_EVENT = 'tailorbird:open-tutorial';

interface TutorialStep {
  badge: string;
  title: string;
  subtitle: string;
  description: string;
  highlights: string[];
  route: string;
  ctaLabel: string;
  icon: React.ComponentType<{ className?: string }>;
}

const STEPS: TutorialStep[] = [
  {
    badge: 'Step 01 · My Wardrobe',
    title: 'Add Your Clothes',
    subtitle: 'Build your searchable closet',
    description:
      'Upload photos of your tops, trousers, dresses, outerwear, and footwear. TailorBird tags each piece by category, color, season, and occasion.',
    highlights: [
      'Every recommendation uses only your real, owned wardrobe items.',
      'Mark special pieces for occasions like Office, Party, or Wedding.',
      'Review and fine-tune garment tags anytime in My Wardrobe.',
    ],
    route: '/wardrobe',
    ctaLabel: 'Open My Wardrobe',
    icon: Shirt,
  },
  {
    badge: 'Step 02 · Daily Fit',
    title: 'Daily Outfit Recommendations',
    subtitle: 'Matched to occasion & local weather',
    description:
      'Choose an occasion—Office, College, Date Night, Gym, or Wedding—and get a complete outfit tuned to today’s forecast.',
    highlights: [
      'Matches tops, bottoms, and footwear for color and formality balance.',
      'Suggests close alternatives or shows Wardrobe Gaps if pieces are missing.',
      'Only recommends items from your wardrobe.',
    ],
    route: '/daily-fit',
    ctaLabel: 'Explore Daily Fit',
    icon: SunMedium,
  },
  {
    badge: 'Step 03 · 7-Day Rack',
    title: '7-Day Side-by-Side Wardrobe Stacks',
    subtitle: 'Maximum variety across your entire week',
    description:
      'Your Weekly Planner displays Monday through Sunday as 7 side-by-side garment stacks. Click any day stack to open its floating outfit card.',
    highlights: [
      'Optimizes all 7 days together to maximize unique tops, bottoms, and outfits.',
      'Avoids repeating the same primary garment on consecutive days.',
      'Regenerate any single day without altering the rest of your week.',
    ],
    route: '/planner',
    ctaLabel: 'View Weekly Rack',
    icon: CalendarDays,
  },
  {
    badge: 'Step 04 · Smart Rotation',
    title: 'Wear Tracking & Laundry Cycle',
    subtitle: 'Keep your closet rotation effortless',
    description:
      'Tap "Wear This Outfit" when you wear a look. TailorBird tracks wear counts, moves items into laundry when due, and brings them back automatically.',
    highlights: [
      'Prevents recently worn outfits from dominating tomorrow’s suggestions.',
      'Flags reused pieces transparently when wardrobe alternatives are limited.',
      'Reopen this guide anytime from the sidebar.',
    ],
    route: '/daily-fit',
    ctaLabel: 'Start Styling',
    icon: RotateCcw,
  },
];

interface WardrobeTutorialModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export const WardrobeTutorialModal: React.FC<WardrobeTutorialModalProps> = ({ isOpen, onClose }) => {
  const [stepIdx, setStepIdx] = useState(0);
  const navigate = useNavigate();

  useEffect(() => {
    if (isOpen) setStepIdx(0);
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') handleFinish();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [isOpen]);

  if (!isOpen) return null;

  const step = STEPS[stepIdx];
  const Icon = step.icon;
  const isLast = stepIdx === STEPS.length - 1;

  const markCompleted = () => {
    try {
      localStorage.setItem(TUTORIAL_STORAGE_KEY, 'true');
    } catch {
      // ignore storage errors
    }
  };

  const handleFinish = () => {
    markCompleted();
    onClose();
  };

  const handleJump = () => {
    markCompleted();
    onClose();
    navigate(step.route);
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-[#232923]/55 dark:bg-black/70 backdrop-blur-xs flex items-center justify-center p-4"
      onClick={handleFinish}
    >
      <div
        className="w-full max-w-xl bg-white dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] rounded-[4px] shadow-soft-xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="wardrobe-rail" />

        {/* Header */}
        <div className="px-6 pt-5 pb-4 border-b border-[#DDD8CC] dark:border-[#343B36] flex items-center justify-between bg-[#EFEAE0] dark:bg-[#1F2421]">
          <div className="flex items-center gap-2.5">
            <TailorBirdMark size={32} />
            <div>
              <p className="text-[10px] font-sans font-bold uppercase tracking-[0.16em] text-[#23483E] dark:text-[#79A896]">
                {step.badge}
              </p>
              <h2 className="text-lg font-sans font-bold text-[#232923] dark:text-[#F5F1E8]">
                Quick Guide
              </h2>
            </div>
          </div>

          <button
            onClick={handleFinish}
            aria-label="Close tutorial"
            className="p-1.5 rounded-[2px] text-[#656A63] hover:text-[#232923] dark:hover:text-[#F5F1E8] cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Body */}
        <div className="p-6 sm:p-7 space-y-5">
          <div className="flex items-start gap-4">
            <div className="w-12 h-12 rounded-[3px] bg-[#F5F1E8] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] flex items-center justify-center text-[#23483E] dark:text-[#79A896] shrink-0">
              <Icon className="w-6 h-6" />
            </div>
            <div>
              <h3 className="text-2xl font-serif text-[#232923] dark:text-[#F5F1E8] leading-tight">
                {step.title}
              </h3>
              <p className="text-xs font-sans uppercase tracking-[0.12em] text-[#656A63] dark:text-[#A3ABA5] mt-1">
                {step.subtitle}
              </p>
            </div>
          </div>

          <p className="text-sm text-[#232923]/85 dark:text-[#F5F1E8]/85 leading-relaxed font-sans">
            {step.description}
          </p>

          <div className="p-4 rounded-[3px] bg-[#EFEAE0] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] space-y-2">
            {step.highlights.map((h, i) => (
              <div key={i} className="flex items-start gap-2.5 text-xs text-[#656A63] dark:text-[#A3ABA5] font-sans">
                <CheckCircle2 className="w-4 h-4 text-[#23483E] dark:text-[#79A896] shrink-0 mt-0.5" />
                <span>{h}</span>
              </div>
            ))}
          </div>

          {/* Step dots */}
          <div className="flex items-center justify-center gap-2 pt-1">
            {STEPS.map((s, idx) => (
              <button
                key={s.badge}
                onClick={() => setStepIdx(idx)}
                aria-label={`Go to step ${idx + 1}`}
                className={cn(
                  'h-1.5 rounded-full transition-all cursor-pointer',
                  idx === stepIdx
                    ? 'w-7 bg-[#23483E] dark:bg-[#79A896]'
                    : 'w-2 bg-[#DDD8CC] dark:bg-[#343B36] hover:bg-[#23483E]'
                )}
              />
            ))}
          </div>
        </div>

        {/* Footer */}
        <div className="px-6 py-4 border-t border-[#DDD8CC] dark:border-[#343B36] bg-[#EFEAE0]/60 dark:bg-[#262C28]/50 flex items-center justify-between gap-3 flex-wrap">
          <div className="flex items-center gap-2">
            {stepIdx > 0 ? (
              <button
                onClick={() => setStepIdx((i) => Math.max(0, i - 1))}
                className="inline-flex items-center gap-1 px-3 py-2 rounded-[2px] border border-[#DDD8CC] dark:border-[#343B36] text-xs font-sans font-semibold text-[#232923] dark:text-[#F5F1E8] hover:border-[#23483E] cursor-pointer"
              >
                <ChevronLeft className="w-3.5 h-3.5" />
                <span>Back</span>
              </button>
            ) : (
              <button
                onClick={handleFinish}
                className="px-3 py-2 text-xs font-sans uppercase tracking-[0.12em] text-[#656A63] hover:text-[#232923] dark:hover:text-[#F5F1E8] cursor-pointer"
              >
                Skip Tour
              </button>
            )}
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={handleJump}
              className="px-3.5 py-2 rounded-[2px] border border-[#23483E]/40 text-xs font-sans font-semibold text-[#23483E] dark:text-[#79A896] hover:bg-[#23483E]/10 cursor-pointer"
            >
              {step.ctaLabel}
            </button>

            {isLast ? (
              <button
                onClick={handleFinish}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-[2px] bg-[#232923] dark:bg-[#F5F1E8] text-white dark:text-[#232923] text-xs font-sans font-semibold uppercase tracking-[0.12em] hover:bg-[#23483E] dark:hover:bg-white cursor-pointer"
              >
                <span>Finish Guide</span>
              </button>
            ) : (
              <button
                onClick={() => setStepIdx((i) => Math.min(STEPS.length - 1, i + 1))}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-[2px] bg-[#232923] dark:bg-[#F5F1E8] text-white dark:text-[#232923] text-xs font-sans font-semibold uppercase tracking-[0.12em] hover:bg-[#23483E] dark:hover:bg-white cursor-pointer"
              >
                <span>Next</span>
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
