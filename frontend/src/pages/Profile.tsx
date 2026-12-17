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
    { name: 'Tops', value: wardrobe.filter((i) => i.category === 'Tops').length, color: '#222321' },
    { name: 'Bottoms', value: wardrobe.filter((i) => i.category === 'Bottoms').length, color: '#713D46' },
    { name: 'Outerwear', value: wardrobe.filter((i) => i.category === 'Outerwear').length, color: '#626B54' },
    { name: 'Shoes', value: wardrobe.filter((i) => i.category === 'Shoes').length, color: '#73736D' },
    { name: 'Accessories', value: wardrobe.filter((i) => i.category === 'Accessories' || i.category === 'Bags').length, color: '#B3747D' },
  ].filter((d) => d.value > 0);

  const handleRefresh = async () => {
    await refreshData();
  };

  return (
    <AppShell>
      <PullToRefresh onRefresh={handleRefresh}>
        {/* Profile Header Card */}
        <div className="bg-white dark:bg-[#201E1B] rounded-[3px] border border-[#DEDDD7] dark:border-[#302E29] p-6 sm:p-8 mb-8 transition-colors shadow-xs">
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
                  <h1 className="text-3xl sm:text-4xl font-serif font-normal text-[#222321] dark:text-[#F2EFE9] tracking-tight">
                    {currentUser.name}
                  </h1>
                  <p className="text-xs font-sans text-[#73736D] dark:text-[#B3747D]">@{currentUser.username}</p>
                </div>

                <div className="flex items-center justify-center sm:justify-end gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => navigate('/settings')}
                    icon={<Settings className="w-4 h-4" />}
                    className="rounded-[2px] border-[#DEDDD7] dark:border-[#302E29] uppercase tracking-[0.1em] text-xs"
                  >
                    Preferences
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => setIsEditProfileOpen(true)}
                    className="rounded-[2px] border-[#DEDDD7] dark:border-[#302E29] uppercase tracking-[0.1em] text-xs"
                  >
                    Edit Profile
                  </Button>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-center sm:justify-start gap-3 sm:gap-4 text-xs text-[#73736D] dark:text-[#DEDDD7] mb-5">
                {currentUser.location && (
                  <span className="flex items-center gap-1.5">
                    <MapPin className="w-3.5 h-3.5 text-[#713D46]" />
                    {currentUser.location}
                  </span>
                )}
                <span className="flex items-center gap-1.5 font-sans">
                  <Calendar className="w-3.5 h-3.5 text-[#713D46]" />
                  {currentUser.joinedDate}
                </span>
                {currentUser.gender && currentUser.gender !== 'prefer-not-to-say' && (
                  <span className="garment-tag text-[#713D46] dark:text-[#B3747D]">
                    {currentUser.gender}
                  </span>
                )}
              </div>

              {/* Private Wardrobe Stat */}
              <div className="flex items-center justify-center sm:justify-start gap-6 pt-4 border-t border-[#DEDDD7] dark:border-[#302E29]">
                <div className="text-center sm:text-left">
                  <span className="text-2xl sm:text-3xl font-light font-serif text-[#222321] dark:text-[#F2EFE9] inline-flex items-center justify-center sm:justify-start gap-1">
                    {wardrobe.length}
                    <Lock className="w-3 h-3 text-[#73736D] opacity-70" />
                  </span>
                  <span className="block text-[9px] sm:text-[10px] text-[#73736D] dark:text-[#B3747D] uppercase tracking-[0.12em] font-medium">Wardrobe</span>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Style Preferences & Wardrobe Analytics Box */}
        <div className="grid grid-cols-1 md:grid-cols-12 gap-6 mb-8">
          {/* Style Preferences */}
          <div className="md:col-span-7 bg-white dark:bg-[#201E1B] rounded-[3px] p-5 sm:p-6 border border-[#DEDDD7] dark:border-[#302E29] shadow-xs">
            <div className="flex items-center gap-2 mb-3">
              <Sliders className="w-4 h-4 text-[#713D46] dark:text-[#B3747D]" />
              <h3 className="text-[10px] font-sans font-medium uppercase tracking-[0.16em] text-[#73736D] dark:text-[#B3747D]">
                Style Preferences
              </h3>
            </div>
            <div className="flex flex-wrap gap-2 mb-4">
              {currentUser.preferences.styles.map((style) => (
                <span
                  key={style}
                  className="bg-[#EDEBE6] dark:bg-[#24221F] text-[#222321] dark:text-[#F2EFE9] text-[10px] uppercase tracking-[0.1em] font-medium px-3 py-1.5 rounded-[2px] border border-[#DEDDD7] dark:border-[#302E29]"
                >
                  {style}
                </span>
              ))}
            </div>

            {currentUser.preferences.favoriteColors && currentUser.preferences.favoriteColors.length > 0 && (
              <p className="text-xs text-[#73736D] dark:text-[#DEDDD7] leading-relaxed font-sans">
                <strong className="text-[#222321] dark:text-[#F2EFE9] font-semibold">Colors:</strong>{' '}
                {currentUser.preferences.favoriteColors.join(', ')}
              </p>
            )}
            <p className="text-xs text-[#73736D] dark:text-[#DEDDD7] leading-relaxed mt-1 font-sans">
              <strong className="text-[#222321] dark:text-[#F2EFE9] font-semibold">Climate:</strong>{' '}
              {currentUser.preferences.climatePreference || 'Moderate'}
            </p>
          </div>

          {/* Lightweight Custom SVG Wardrobe Breakdown */}
          <div className="md:col-span-5 bg-white dark:bg-[#201E1B] rounded-[3px] p-5 sm:p-6 border border-[#DEDDD7] dark:border-[#302E29] shadow-xs flex flex-col justify-between">
            <div className="flex items-center justify-between mb-3">
              <span className="text-[10px] font-sans font-medium uppercase tracking-[0.16em] text-[#73736D] dark:text-[#B3747D] flex items-center gap-1.5">
                <PieIcon className="w-3.5 h-3.5 text-[#713D46] dark:text-[#B3747D]" />
                Wardrobe Mix
              </span>
              <span className="text-xs font-sans text-[#73736D] dark:text-[#DEDDD7]">{wardrobe.length} Pieces</span>
            </div>

            {categoryData.length === 0 ? (
              <div className="h-32 flex items-center justify-center text-xs text-[#73736D] dark:text-[#A3A098]">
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
                    <span className="text-base font-sans font-extrabold text-[#222321] dark:text-[#F2EFE9] leading-none">
                      {hoveredCatIndex !== null && categoryData[hoveredCatIndex]
                        ? categoryData[hoveredCatIndex].value
                        : wardrobe.length}
                    </span>
                    <span className="text-[9px] font-sans uppercase tracking-wider text-[#73736D] dark:text-[#A3A098] mt-0.5 max-w-[60px] truncate">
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
                        <span className="truncate text-[#222321] dark:text-[#F2EFE9] font-medium">
                          {entry.name}
                        </span>
                      </span>
                      <span className="font-sans text-[11px] text-[#73736D] dark:text-[#A3A098] ml-2">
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
          <div className="flex items-center gap-2 border-b border-[#DEDDD7] dark:border-[#302E29] pb-3 mb-6">
            <Sliders className="w-3.5 h-3.5 text-[#713D46] dark:text-[#B3747D]" />
            <span className="text-xs font-semibold uppercase tracking-[0.12em] text-[#713D46] dark:text-[#B3747D]">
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
