import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Shirt,
  Sparkles,
  CalendarDays,
  RotateCcw,
  ChevronRight,
  ChevronLeft,
  X,
  CheckCircle2,
  BookOpen,
} from 'lucide-react';
import { cn } from '../../utils/cn';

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
    badge: 'Step 01 · Digital Closet',
    title: 'Catalog Your Wardrobe',
    subtitle: 'Build the foundation of your personal atelier',
    description:
      'Upload photos of your tops, trousers, dresses, outerwear, and footwear. TailorBird classifies each piece by category, color, season, and formality.',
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
    badge: 'Step 02 · Daily Curation',
    title: 'Daily AI Outfit Recommendations',
    subtitle: 'Dressed for the occasion & local weather',
    description:
      'Choose an occasion—Office, College, Date Night, Gym, or Wedding—and TailorBird composes a complete outfit tailored to today’s forecast.',
    highlights: [
      'Matches tops, bottoms, and footwear for color and formality harmony.',
      'Suggests close alternatives or highlights exact Wardrobe Gaps if items are missing.',
      'Never fabricates items you do not own.',
    ],
    route: '/daily-fit',
    ctaLabel: 'Explore Daily Fit',
    icon: Sparkles,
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
    route: '/home',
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
      className="fixed inset-0 z-50 bg-[#29202B]/55 dark:bg-black/70 backdrop-blur-xs flex items-center justify-center p-4"
      onClick={handleFinish}
    >
      <div
        className="w-full max-w-xl bg-white dark:bg-[#1A151C] border border-[#DCD4CC] dark:border-[#392F3E] rounded-[4px] shadow-soft-xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="wardrobe-rail" />

        {/* Header */}
        <div className="px-6 pt-5 pb-4 border-b border-[#DCD4CC] dark:border-[#392F3E] flex items-center justify-between bg-[#FAF6F0] dark:bg-[#241D27]">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-[3px] bg-[#29202B] dark:bg-[#F3EEE8] text-white dark:text-[#29202B] flex items-center justify-center">
              <BookOpen className="w-4 h-4" />
            </div>
            <div>
              <p className="text-[10px] font-mono font-bold uppercase tracking-[0.18em] text-[#743C49] dark:text-[#D5A6A0]">
                {step.badge}
              </p>
              <h2 className="text-lg font-serif font-semibold text-[#29202B] dark:text-[#F3EEE8]">
                TailorBird Wardrobe Guide
              </h2>
            </div>
          </div>

          <button
            onClick={handleFinish}
            aria-label="Close tutorial"
            className="p-1.5 rounded-[2px] text-[#6D7068] hover:text-[#29202B] dark:hover:text-[#F3EEE8] cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Body */}
        <div className="p-6 sm:p-7 space-y-5">
          <div className="flex items-start gap-4">
            <div className="w-12 h-12 rounded-[3px] bg-[#F3EEE8] dark:bg-[#241D27] border border-[#DCD4CC] dark:border-[#392F3E] flex items-center justify-center text-[#743C49] dark:text-[#D5A6A0] shrink-0">
              <Icon className="w-6 h-6" />
            </div>
            <div>
              <h3 className="text-2xl font-serif text-[#29202B] dark:text-[#F3EEE8] leading-tight">
                {step.title}
              </h3>
              <p className="text-xs font-mono uppercase tracking-[0.12em] text-[#6D7068] dark:text-[#A89E9B] mt-1">
                {step.subtitle}
              </p>
            </div>
          </div>

          <p className="text-sm text-[#29202B]/85 dark:text-[#F3EEE8]/85 leading-relaxed font-sans">
            {step.description}
          </p>

          <div className="p-4 rounded-[3px] bg-[#FAF6F0] dark:bg-[#241D27] border border-[#DCD4CC] dark:border-[#392F3E] space-y-2">
            {step.highlights.map((h, i) => (
              <div key={i} className="flex items-start gap-2.5 text-xs text-[#6D7068] dark:text-[#A89E9B] font-sans">
                <CheckCircle2 className="w-4 h-4 text-[#743C49] dark:text-[#D5A6A0] shrink-0 mt-0.5" />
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
                    ? 'w-7 bg-[#743C49] dark:bg-[#D5A6A0]'
                    : 'w-2 bg-[#DCD4CC] dark:bg-[#392F3E] hover:bg-[#B49B82]'
                )}
              />
            ))}
          </div>
        </div>

        {/* Footer */}
        <div className="px-6 py-4 border-t border-[#DCD4CC] dark:border-[#392F3E] bg-[#FAF6F0]/60 dark:bg-[#201824]/50 flex items-center justify-between gap-3 flex-wrap">
          <div className="flex items-center gap-2">
            {stepIdx > 0 ? (
              <button
                onClick={() => setStepIdx((i) => Math.max(0, i - 1))}
                className="inline-flex items-center gap-1 px-3 py-2 rounded-[2px] border border-[#DCD4CC] dark:border-[#392F3E] text-xs font-sans font-semibold text-[#29202B] dark:text-[#F3EEE8] hover:border-[#743C49] cursor-pointer"
              >
                <ChevronLeft className="w-3.5 h-3.5" />
                <span>Back</span>
              </button>
            ) : (
              <button
                onClick={handleFinish}
                className="px-3 py-2 text-xs font-mono uppercase tracking-[0.12em] text-[#6D7068] hover:text-[#29202B] dark:hover:text-[#F3EEE8] cursor-pointer"
              >
                Skip Tour
              </button>
            )}
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={handleJump}
              className="px-3.5 py-2 rounded-[2px] border border-[#743C49]/40 text-xs font-sans font-semibold text-[#743C49] dark:text-[#D5A6A0] hover:bg-[#743C49]/10 cursor-pointer"
            >
              {step.ctaLabel}
            </button>

            {isLast ? (
              <button
                onClick={handleFinish}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-[2px] bg-[#29202B] dark:bg-[#F3EEE8] text-white dark:text-[#29202B] text-xs font-sans font-semibold uppercase tracking-[0.12em] hover:bg-[#743C49] dark:hover:bg-white cursor-pointer"
              >
                <span>Finish Guide</span>
              </button>
            ) : (
              <button
                onClick={() => setStepIdx((i) => Math.min(STEPS.length - 1, i + 1))}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-[2px] bg-[#29202B] dark:bg-[#F3EEE8] text-white dark:text-[#29202B] text-xs font-sans font-semibold uppercase tracking-[0.12em] hover:bg-[#743C49] dark:hover:bg-white cursor-pointer"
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
