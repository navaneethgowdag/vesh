import React from 'react';
import { useNavigate } from 'react-router-dom';
import { SunMedium } from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { WeatherCard } from '../ui/WeatherCard';
import { Button } from '../ui/Button';

export const RightSidebar: React.FC = () => {
  const { dailyFit } = useApp();
  const navigate = useNavigate();

  return (
    <aside className="hidden xl:flex flex-col w-80 2xl:w-96 h-screen sticky top-0 p-6 overflow-y-auto space-y-6 select-none border-l border-[#DFE2DB] dark:border-[#302E29] bg-[#FFFFFF] dark:bg-[#1C1B18] transition-colors">
      {/* Weather Widget */}
      <div>
        <h4 className="text-xs font-semibold text-[#747970] dark:text-[#A3A098] mb-2.5">
          Local Weather
        </h4>
        <WeatherCard />
      </div>

      {/* Daily Fit Highlight Teaser */}
      {dailyFit && (
        <div className="bg-[#FAFAF7] dark:bg-[#24221F] border border-[#DFE2DB] dark:border-[#302E29] rounded-[3px] p-4">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <span className="p-1.5 rounded-[2px] bg-[#52664A]/10 text-[#52664A] dark:text-[#78916C]">
                <SunMedium className="w-3.5 h-3.5" />
              </span>
              <span className="text-xs font-semibold text-[#20231F] dark:text-[#F2EFE9]">
                Today&apos;s Outfit
              </span>
            </div>
            <span className="text-[11px] tabular-nums font-semibold text-[#52664A] dark:text-[#78916C] bg-white dark:bg-[#171614] border border-[#DFE2DB] dark:border-[#302E29] px-2 py-0.5 rounded-[2px]">
              {dailyFit.score}% Match
            </span>
          </div>

          <p className="type-card-title font-sans text-[#20231F] dark:text-[#F2EFE9] line-clamp-1 mb-1">
            {dailyFit.outfit?.title || 'Today’s Outfit'}
          </p>
          <p className="type-caption text-[#747970] dark:text-[#A3A098] line-clamp-2 mb-3">
            {dailyFit.explanation?.weatherMatch || dailyFit.explanation?.styleMatch || dailyFit.outfit?.description || 'Matched to today’s weather and schedule.'}
          </p>

          <Button
            size="sm"
            variant="outline"
            onClick={() => navigate('/daily-fit')}
            className="w-full text-xs min-h-[38px]"
          >
            View Outfit
          </Button>
        </div>
      )}
    </aside>
  );
};
