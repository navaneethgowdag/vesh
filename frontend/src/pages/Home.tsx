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
        <div className="max-w-4xl mx-auto space-y-8 sm:space-y-12 select-none">
          {/* Greeting Header */}
          <div className="flex flex-row items-start sm:items-end justify-between gap-3 pb-5 sm:pb-6 border-b border-[#EAE3D8] dark:border-[#36322D]">
            <div className="min-w-0">
              <p className="text-xs font-sans font-semibold text-[#75624D] dark:text-[#C2AB95] mb-1">
                {formattedDate}
              </p>
              <h1 className="text-2xl sm:text-4xl font-sans font-extrabold text-[#25231F] dark:text-[#F8F6F1] tracking-tight leading-tight break-words">
                {getGreeting()},{' '}
                <span className="text-[#743C49] dark:text-[#D5A6A0]">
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
