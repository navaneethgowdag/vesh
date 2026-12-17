import React, { useEffect } from 'react';
import { AppShell } from '../components/layout/AppShell';
import { PullToRefresh } from '../components/ui/PullToRefresh';
import { DailyEditRecommendation } from '../components/recommendation/DailyEditRecommendation';
import { useApp, useCurrentUser } from '../context/AppContext';

export const Home: React.FC = () => {
  const currentUser = useCurrentUser();
  const {
    wardrobe,
    weather,
    dailyFit,
    dailyFitError,
    activeOccasion,
    loadActiveDailyFit,
    regenerateDailyFit,
    wearDailyFit,
    undoWearDailyFit,
    isGeneratingDailyFit,
    showToast,
  } = useApp();

  // Time-aware greeting
  const getGreeting = () => {
    const hour = new Date().getHours();
    if (hour < 12) return 'Good morning';
    if (hour < 18) return 'Good afternoon';
    return 'Good evening';
  };

  const formattedDate = new Intl.DateTimeFormat('en-US', {
    weekday: 'long',
    month: 'long',
    day: 'numeric',
  }).format(new Date());

  const dailyFitInitRef = React.useRef<boolean>(false);

  // Hydrate Daily Fit once when wardrobe is ready and dailyFit isn't loaded yet
  useEffect(() => {
    if (!currentUser?.id || wardrobe.length === 0) return;
    if (dailyFit) {
      dailyFitInitRef.current = true;
      return;
    }
    if (dailyFitInitRef.current) return;
    dailyFitInitRef.current = true;
    loadActiveDailyFit();
  }, [currentUser?.id, wardrobe.length, dailyFit, loadActiveDailyFit]);

  // Handle Regenerate
  const handleRegenerate = async () => {
    if (isGeneratingDailyFit) return;
    await regenerateDailyFit(activeOccasion);
  };

  return (
    <AppShell>
      <PullToRefresh onRefresh={async () => { await loadActiveDailyFit(activeOccasion); }}>
        <div className="space-y-8 sm:space-y-10 select-none">
          {/* Greeting Header */}
          <div className="flex flex-row items-start sm:items-end justify-between gap-3 pb-5 sm:pb-6 border-b border-[#DEDDD7] dark:border-[#302E29]">
            <div className="min-w-0">
              <p className="text-xs font-medium text-[#626B54] dark:text-[#8C967B] mb-1">
                {formattedDate}
              </p>
              <h1 className="text-3xl sm:text-4xl lg:text-[42px] font-serif font-medium text-[#222321] dark:text-[#F2EFE9] tracking-tight leading-tight break-words">
                {getGreeting()},{' '}
                <span className="italic font-normal text-[#713D46] dark:text-[#B3747D]">
                  {currentUser?.name?.split(' ')[0] || 'Member'}
                </span>
              </h1>
            </div>
          </div>

          {/* ----------------------------------------------------------- */}
          {/* SECTION 1: CLOTHING RECOMMENDATIONS (CENTERPIECE) */}
          {/* ----------------------------------------------------------- */}
          <DailyEditRecommendation
            dailyFit={dailyFit}
            dailyFitError={dailyFitError}
            weather={weather}
            activeOccasion={activeOccasion}
            isGenerating={isGeneratingDailyFit}
            wardrobeCount={wardrobe.length}
            onRegenerate={handleRegenerate}
            onRetry={() => loadActiveDailyFit(activeOccasion)}
            onWear={wearDailyFit}
            onUndoWear={undoWearDailyFit}
            showToast={showToast}
          />
        </div>
      </PullToRefresh>
    </AppShell>
  );
};
