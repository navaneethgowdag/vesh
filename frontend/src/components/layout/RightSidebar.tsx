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
    <aside className="hidden xl:flex flex-col w-80 2xl:w-96 h-screen sticky top-0 p-6 overflow-y-auto space-y-6 select-none border-l border-[#DCD4CC] dark:border-[#392F3E] bg-[#FFFFFF] dark:bg-[#1A151C] transition-colors">
      {/* Weather Widget */}
      <div>
        <h4 className="type-label text-[#59554E] dark:text-[#C8BFB3] mb-2.5">
          Local Weather
        </h4>
        <WeatherCard />
      </div>

      {/* Daily Fit Highlight Teaser */}
      {dailyFit && (
        <div className="bg-[#FAF6F0] dark:bg-[#241D27] border border-[#DCD4CC] dark:border-[#392F3E] rounded-[2px] p-4 shadow-xs">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <span className="p-1 rounded-[2px] bg-[#743C49]/15 text-[#743C49] dark:text-[#D5A6A0]">
                <SunMedium className="w-3.5 h-3.5" />
              </span>
              <span className="type-label text-[#29202B] dark:text-[#F3EEE8]">
                Today&apos;s Outfit
              </span>
            </div>
            <span className="type-metric font-bold text-[#743C49] dark:text-[#D5A6A0] bg-white dark:bg-[#1A151C] border border-[#DCD4CC] dark:border-[#392F3E] px-2 py-0.5 rounded-[2px]">
              {dailyFit.score}% Match
            </span>
          </div>

          <p className="type-card-title font-sans text-[#29202B] dark:text-[#F3EEE8] line-clamp-1 mb-1">
            {dailyFit.outfit?.title || 'Today’s Outfit'}
          </p>
          <p className="type-caption text-[#59554E] dark:text-[#C8BFB3] line-clamp-2 mb-3">
            {dailyFit.explanation?.weatherMatch || dailyFit.explanation?.styleMatch || dailyFit.outfit?.description || 'Matched to today’s weather and schedule.'}
          </p>

          <Button
            size="sm"
            variant="outline"
            onClick={() => navigate('/daily-fit')}
            className="w-full text-xs min-h-[38px] uppercase tracking-[0.08em]"
          >
            View Outfit →
          </Button>
        </div>
      )}
    </aside>
  );
};
