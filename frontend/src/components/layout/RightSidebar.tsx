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
    <aside className="hidden xl:flex flex-col w-80 2xl:w-96 h-screen sticky top-0 p-6 overflow-y-auto space-y-6 select-none border-l border-[#DDD8CC] dark:border-[#343B36] bg-[#FFFFFF] dark:bg-[#1C1B18] transition-colors">
      {/* Weather Widget */}
      <div>
        <h4 className="text-xs font-semibold text-[#656A63] dark:text-[#A3ABA5] mb-2.5">
          Local Weather
        </h4>
        <WeatherCard />
      </div>

      {/* Daily Fit Highlight Teaser */}
      {dailyFit && (
        <div className="bg-[#F5F1E8] dark:bg-[#262C28] border border-[#DDD8CC] dark:border-[#343B36] rounded-[3px] p-4">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <span className="p-1.5 rounded-[2px] bg-[#23483E]/10 text-[#23483E] dark:text-[#79A896]">
                <SunMedium className="w-3.5 h-3.5" />
              </span>
              <span className="text-xs font-semibold text-[#232923] dark:text-[#F5F1E8]">
                Today&apos;s Outfit
              </span>
            </div>
            <span className="text-[11px] tabular-nums font-semibold text-[#23483E] dark:text-[#79A896] bg-white dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] px-2 py-0.5 rounded-[2px]">
              {dailyFit.score}% Match
            </span>
          </div>

          <p className="type-card-title font-sans text-[#232923] dark:text-[#F5F1E8] line-clamp-1 mb-1">
            {dailyFit.outfit?.title || 'Today’s Outfit'}
          </p>
          <p className="type-caption text-[#656A63] dark:text-[#A3ABA5] line-clamp-2 mb-3">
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
