import React, { useState, lazy, Suspense } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Settings,
  Sliders,
  MapPin,
  Calendar,
  PieChart as PieIcon,
  Lock,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { Avatar } from '../components/ui/Avatar';
import { Button } from '../components/ui/Button';
import { StylingProfileManager } from '../components/profile/StylingProfileManager';
import { PullToRefresh } from '../components/ui/PullToRefresh';
import { useApp, useCurrentUser } from '../context/AppContext';

const EditProfileModal = lazy(() =>
  import('../components/profile/EditProfileModal').then((m) => ({ default: m.EditProfileModal }))
);

export const Profile: React.FC = () => {
  const { wardrobe, refreshData } = useApp();
  const currentUser = useCurrentUser();
  const navigate = useNavigate();

  const [isEditProfileOpen, setIsEditProfileOpen] = useState(false);
  const [hoveredCatIndex, setHoveredCatIndex] = useState<number | null>(null);

  // Wardrobe distribution data
  const categoryData = [
    { name: 'Tops', value: wardrobe.filter((i) => i.category === 'Tops').length, color: '#29202B' },
    { name: 'Bottoms', value: wardrobe.filter((i) => i.category === 'Bottoms').length, color: '#743C49' },
    { name: 'Outerwear', value: wardrobe.filter((i) => i.category === 'Outerwear').length, color: '#B49B82' },
    { name: 'Shoes', value: wardrobe.filter((i) => i.category === 'Shoes').length, color: '#6D7068' },
    { name: 'Accessories', value: wardrobe.filter((i) => i.category === 'Accessories' || i.category === 'Bags').length, color: '#D5A6A0' },
  ].filter((d) => d.value > 0);

  const handleRefresh = async () => {
    await refreshData();
  };

  return (
    <AppShell>
      <PullToRefresh onRefresh={handleRefresh}>
        {/* Profile Header Card */}
        <div className="bg-white dark:bg-[#1F1922] rounded-[3px] border border-[#DCD4CC] dark:border-[#392F3E] p-6 sm:p-8 mb-8 transition-colors shadow-xs">
          <div className="flex flex-col sm:flex-row items-center sm:items-start gap-6 sm:gap-8">
            <Avatar
              src={currentUser.avatar}
              alt={currentUser.name}
              size="2xl"
              isVerified={currentUser.isVerified}
            />

            <div className="flex-1 text-center sm:text-left min-w-0">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-2">
                <div>
                  <h1 className="text-3xl sm:text-4xl font-serif font-normal text-[#29202B] dark:text-[#F3EEE8] tracking-tight">
                    {currentUser.name}
                  </h1>
                  <p className="text-xs font-mono text-[#777078] dark:text-[#D5A6A0]">@{currentUser.username}</p>
                </div>

                <div className="flex items-center justify-center sm:justify-end gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => navigate('/settings')}
                    icon={<Settings className="w-4 h-4" />}
                    className="rounded-[2px] border-[#DCD4CC] dark:border-[#392F3E] uppercase tracking-[0.1em] text-xs"
                  >
                    Preferences
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => setIsEditProfileOpen(true)}
                    className="rounded-[2px] border-[#DCD4CC] dark:border-[#392F3E] uppercase tracking-[0.1em] text-xs"
                  >
                    Edit Profile
                  </Button>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-center sm:justify-start gap-3 sm:gap-4 text-xs text-[#777078] dark:text-[#DCD4CC] mb-5">
                {currentUser.location && (
                  <span className="flex items-center gap-1.5">
                    <MapPin className="w-3.5 h-3.5 text-[#743C49]" />
                    {currentUser.location}
                  </span>
                )}
                <span className="flex items-center gap-1.5 font-mono">
                  <Calendar className="w-3.5 h-3.5 text-[#743C49]" />
                  {currentUser.joinedDate}
                </span>
                {currentUser.gender && currentUser.gender !== 'prefer-not-to-say' && (
                  <span className="garment-tag text-[#743C49] dark:text-[#D5A6A0]">
                    {currentUser.gender}
                  </span>
                )}
              </div>

              {/* Private Wardrobe Stat */}
              <div className="flex items-center justify-center sm:justify-start gap-6 pt-4 border-t border-[#DCD4CC] dark:border-[#392F3E]">
                <div className="text-center sm:text-left">
                  <span className="text-2xl sm:text-3xl font-light font-serif text-[#29202B] dark:text-[#F3EEE8] inline-flex items-center justify-center sm:justify-start gap-1">
                    {wardrobe.length}
                    <Lock className="w-3 h-3 text-[#777078] opacity-70" />
                  </span>
                  <span className="block text-[9px] sm:text-[10px] text-[#777078] dark:text-[#D5A6A0] uppercase tracking-[0.12em] font-medium">Wardrobe</span>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Style Preferences & Wardrobe Analytics Box */}
        <div className="grid grid-cols-1 md:grid-cols-12 gap-6 mb-8">
          {/* Style Preferences */}
          <div className="md:col-span-7 bg-white dark:bg-[#1F1922] rounded-[3px] p-5 sm:p-6 border border-[#DCD4CC] dark:border-[#392F3E] shadow-xs">
            <div className="flex items-center gap-2 mb-3">
              <Sliders className="w-4 h-4 text-[#743C49] dark:text-[#D5A6A0]" />
              <h3 className="text-[10px] font-mono font-medium uppercase tracking-[0.16em] text-[#777078] dark:text-[#D5A6A0]">
                Style Preferences
              </h3>
            </div>
            <div className="flex flex-wrap gap-2 mb-4">
              {currentUser.preferences.styles.map((style) => (
                <span
                  key={style}
                  className="bg-[#FAF6F0] dark:bg-[#201824] text-[#29202B] dark:text-[#F3EEE8] text-[10px] uppercase tracking-[0.1em] font-medium px-3 py-1.5 rounded-[2px] border border-[#DCD4CC] dark:border-[#392F3E]"
                >
                  {style}
                </span>
              ))}
            </div>

            {currentUser.preferences.favoriteColors && currentUser.preferences.favoriteColors.length > 0 && (
              <p className="text-xs text-[#777078] dark:text-[#DCD4CC] leading-relaxed font-sans">
                <strong className="text-[#29202B] dark:text-[#F3EEE8] font-semibold">Colors:</strong>{' '}
                {currentUser.preferences.favoriteColors.join(', ')}
              </p>
            )}
            <p className="text-xs text-[#777078] dark:text-[#DCD4CC] leading-relaxed mt-1 font-sans">
              <strong className="text-[#29202B] dark:text-[#F3EEE8] font-semibold">Climate:</strong>{' '}
              {currentUser.preferences.climatePreference || 'Moderate'}
            </p>
          </div>

          {/* Lightweight Custom SVG Wardrobe Breakdown */}
          <div className="md:col-span-5 bg-white dark:bg-[#1F1922] rounded-[3px] p-5 sm:p-6 border border-[#DCD4CC] dark:border-[#392F3E] shadow-xs flex flex-col justify-between">
            <div className="flex items-center justify-between mb-3">
              <span className="text-[10px] font-mono font-medium uppercase tracking-[0.16em] text-[#777078] dark:text-[#D5A6A0] flex items-center gap-1.5">
                <PieIcon className="w-3.5 h-3.5 text-[#743C49] dark:text-[#D5A6A0]" />
                Wardrobe Mix
              </span>
              <span className="text-xs font-mono text-[#777078] dark:text-[#DCD4CC]">{wardrobe.length} Pieces</span>
            </div>

            {categoryData.length === 0 ? (
              <div className="h-32 flex items-center justify-center text-xs text-[#6D7068] dark:text-[#A89E9B]">
                No categorized items yet
              </div>
            ) : (
              <div className="flex items-center gap-4">
                <div className="relative w-28 h-28 shrink-0">
                  <svg viewBox="0 0 100 100" className="w-full h-full -rotate-90" aria-label="Wardrobe mix chart">
                    {(() => {
                      const total = categoryData.reduce((sum, d) => sum + d.value, 0) || 1;
                      const radius = 38;
                      const circumference = 2 * Math.PI * radius;
                      let cumulative = 0;

                      return categoryData.map((entry, idx) => {
                        const fraction = entry.value / total;
                        const gap = categoryData.length > 1 ? 2.5 : 0;
                        const segLength = Math.max(2, fraction * circumference - gap);
                        const offset = -cumulative * circumference;
                        cumulative += fraction;
                        const isHovered = hoveredCatIndex === idx;

                        return (
                          <circle
                            key={entry.name}
                            cx="50"
                            cy="50"
                            r={radius}
                            fill="none"
                            stroke={entry.color}
                            strokeWidth={isHovered ? 13 : 10}
                            strokeDasharray={`${segLength} ${circumference}`}
                            strokeDashoffset={offset}
                            className="transition-all duration-150 cursor-pointer"
                            onMouseEnter={() => setHoveredCatIndex(idx)}
                            onMouseLeave={() => setHoveredCatIndex(null)}
                          />
                        );
                      });
                    })()}
                  </svg>
                  <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none text-center">
                    <span className="text-base font-sans font-extrabold text-[#29202B] dark:text-[#F3EEE8] leading-none">
                      {hoveredCatIndex !== null && categoryData[hoveredCatIndex]
                        ? categoryData[hoveredCatIndex].value
                        : wardrobe.length}
                    </span>
                    <span className="text-[9px] font-mono uppercase tracking-wider text-[#6D7068] dark:text-[#A89E9B] mt-0.5 max-w-[60px] truncate">
                      {hoveredCatIndex !== null && categoryData[hoveredCatIndex]
                        ? categoryData[hoveredCatIndex].name
                        : 'Total'}
                    </span>
                  </div>
                </div>

                <div className="flex-1 min-w-0 space-y-1.5">
                  {categoryData.map((entry, idx) => (
                    <div
                      key={entry.name}
                      onMouseEnter={() => setHoveredCatIndex(idx)}
                      onMouseLeave={() => setHoveredCatIndex(null)}
                      className="flex items-center justify-between text-xs cursor-default"
                    >
                      <span className="flex items-center gap-1.5 min-w-0">
                        <span
                          className="w-2.5 h-2.5 rounded-[2px] shrink-0"
                          style={{ backgroundColor: entry.color }}
                        />
                        <span className="truncate text-[#29202B] dark:text-[#F3EEE8] font-medium">
                          {entry.name}
                        </span>
                      </span>
                      <span className="font-mono text-[11px] text-[#6D7068] dark:text-[#A89E9B] ml-2">
                        {entry.value}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Dedicated Styling Profile & Weekly Routine */}
        <div className="mb-12">
          <div className="flex items-center gap-2 border-b border-[#DCD4CC] dark:border-[#392F3E] pb-3 mb-6">
            <Sliders className="w-3.5 h-3.5 text-[#743C49] dark:text-[#D5A6A0]" />
            <span className="text-xs font-semibold uppercase tracking-[0.12em] text-[#743C49] dark:text-[#D5A6A0]">
              Styling Profile &amp; Routine
            </span>
          </div>
          <StylingProfileManager />
        </div>
      </PullToRefresh>

      {/* Edit Profile Modal */}
      {isEditProfileOpen && (
        <Suspense fallback={null}>
          <EditProfileModal
            isOpen={isEditProfileOpen}
            onClose={() => setIsEditProfileOpen(false)}
          />
        </Suspense>
      )}
    </AppShell>
  );
};
