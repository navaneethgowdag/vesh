import React, { useState } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import {
  Sun,
  Moon,
  CloudSun,
  CloudRain,
  CloudSnow,
  CloudLightning,
  Cloud,
  Menu,
  X,
  Shield,
  Calendar as CalendarIcon,
  BarChart2,
  Layers,
  User as UserIcon,
  BookOpen,
  LogOut,
  SunMedium,
  Shirt,
  Bookmark,
  CalendarDays,
} from 'lucide-react';
import { useApp, useCurrentUser } from '../../context/AppContext';
import { useTheme } from '../../context/ThemeContext';
import { Avatar } from '../ui/Avatar';
import { TailorBirdLogo } from '../brand/TailorBirdLogo';
import { AtelierSpinner } from '../ui/LuxuryPageLoader';
import { TUTORIAL_OPEN_EVENT } from '../tutorial/WardrobeTutorialModal';
import { cn } from '../../utils/cn';

const renderWeatherIcon = (iconName: string) => {
  const iconClass = 'w-3.5 h-3.5 text-[#52664A] dark:text-[#78916C]';
  if (iconName === 'sun') return <Sun className={iconClass} />;
  if (iconName === 'cloud-sun') return <CloudSun className={iconClass} />;
  if (iconName === 'cloud-rain') return <CloudRain className={iconClass} />;
  if (iconName === 'cloud-snow') return <CloudSnow className={iconClass} />;
  if (iconName === 'cloud-lightning') return <CloudLightning className={iconClass} />;
  if (iconName === 'cloud') return <Cloud className={iconClass} />;
  return <CloudSun className={iconClass} />;
};

export const TopBar: React.FC = () => {
  const { weather, weatherStatus, isWeatherLoading, wardrobe, logout, showToast } = useApp();
  const { resolvedTheme, toggleTheme } = useTheme();
  const currentUser = useCurrentUser();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);

  const drawerLinks = [
    { name: 'Daily Fit', path: '/daily-fit', icon: SunMedium },
    { name: 'My Wardrobe', path: '/wardrobe', icon: Shirt, count: wardrobe.length },
    { name: 'Saved Collection', path: '/saved', icon: Bookmark },
    { name: 'Occasion Vault', path: '/vault', icon: Shield },
    { name: 'Calendar', path: '/calendar', icon: CalendarIcon },
    { name: 'Weekly Planner', path: '/planner', icon: CalendarDays },
    { name: 'Wardrobe Insights', path: '/insights', icon: BarChart2 },
    { name: 'Wardrobe Gap', path: '/wardrobe-gap', icon: Layers },
    { name: 'My Account', path: '/account', icon: UserIcon },
  ];

  const handleLogout = async () => {
    setMenuOpen(false);
    try {
      await logout();
      showToast('Signed out of TailorBird', 'info');
      navigate('/login');
    } catch {
      navigate('/login');
    }
  };

  return (
    <>
      <header className="lg:hidden sticky top-0 z-30 bg-[#FAFAF7]/95 dark:bg-[#1C1B18]/95 backdrop-blur-md border-b border-[#DFE2DB] dark:border-[#302E29] px-3.5 py-2.5 flex items-center justify-between transition-colors">
        {/* Brand */}
        <TailorBirdLogo size="sm" onClick={() => navigate('/daily-fit')} />

        {/* Right Actions (no duplicate Profile button; Profile lives in MobileNavigation) */}
        <div className="flex items-center gap-1">
          {/* Compact Weather chip */}
          <button
            onClick={() => navigate('/daily-fit')}
            className="flex items-center gap-1 h-9 bg-[#EAECE7] dark:bg-[#24221F] text-[#20231F] dark:text-[#F2EFE9] px-2.5 rounded-[2px] text-xs font-medium border border-[#DFE2DB] dark:border-[#302E29] cursor-pointer"
            aria-label="Weather"
          >
            {isWeatherLoading ? (
              <AtelierSpinner size="xs" />
            ) : weather.city && weatherStatus === 'available' ? (
              <>
                {renderWeatherIcon(weather.icon)}
                <span className="text-[11px] font-semibold tabular-nums">{weather.temp}°C</span>
              </>
            ) : (
              <CloudSun className="w-3.5 h-3.5 text-[#52664A] dark:text-[#78916C]" />
            )}
          </button>

          {/* Theme Toggle */}
          <button
            onClick={toggleTheme}
            className="w-9 h-9 rounded-[2px] flex items-center justify-center text-[#747970] dark:text-[#A3A098] hover:bg-[#EAECE7] dark:hover:bg-[#24221F] transition-colors cursor-pointer"
            aria-label="Toggle Theme"
          >
            {resolvedTheme === 'dark' ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
          </button>

          {/* All Options Mobile Drawer Trigger */}
          <button
            onClick={() => setMenuOpen(true)}
            className="w-9 h-9 rounded-[2px] flex items-center justify-center text-[#20231F] dark:text-[#F2EFE9] bg-[#FAFAF7] dark:bg-[#24221F] border border-[#DFE2DB] dark:border-[#302E29] cursor-pointer"
            aria-label="Open Navigation Menu"
          >
            <Menu className="w-4 h-4" />
          </button>
        </div>
      </header>

      {/* Mobile Slide-Over Wardrobe Menu Drawer */}
      {menuOpen && (
        <div
          className="fixed inset-0 z-50 lg:hidden bg-[#20231F]/50 dark:bg-black/65 backdrop-blur-xs flex justify-end"
          onClick={() => setMenuOpen(false)}
        >
          <div
            className="w-72 max-w-[85vw] h-full bg-white dark:bg-[#1C1B18] border-l border-[#DFE2DB] dark:border-[#302E29] flex flex-col justify-between p-4 overflow-y-auto shadow-soft-xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="space-y-4">
              <div className="flex items-center justify-between pb-3 border-b border-[#DFE2DB] dark:border-[#302E29]">
                <div className="flex items-center gap-2.5 min-w-0">
                  <Avatar src={currentUser.avatar} alt={currentUser.name} size="sm" />
                  <div className="min-w-0">
                    <p className="text-xs font-semibold text-[#20231F] dark:text-[#F2EFE9] truncate">
                      {currentUser.name}
                    </p>
                    <p className="text-[11px] text-[#747970] dark:text-[#A3A098] truncate">
                      @{currentUser.username}
                    </p>
                  </div>
                </div>
                <button
                  onClick={() => setMenuOpen(false)}
                  aria-label="Close Menu"
                  className="p-1.5 rounded-[2px] text-[#747970] hover:text-[#20231F] dark:hover:text-[#F2EFE9] cursor-pointer"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>

              <nav className="space-y-1">
                {drawerLinks.map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.path}
                      to={item.path}
                      onClick={() => setMenuOpen(false)}
                      className={({ isActive }) =>
                        cn(
                          'flex items-center justify-between px-3 py-2.5 rounded-[3px] text-xs font-sans font-medium transition-colors',
                          isActive
                            ? 'bg-[#EAECE7] dark:bg-[#2A2824] text-[#20231F] dark:text-[#F2EFE9] font-semibold'
                            : 'text-[#747970] dark:text-[#A3A098] hover:bg-[#FAFAF7] dark:hover:bg-[#24221F] hover:text-[#20231F] dark:hover:text-[#F2EFE9]'
                        )
                      }
                    >
                      <span className="flex items-center gap-2.5">
                        <Icon className="w-4 h-4" />
                        <span>{item.name}</span>
                      </span>
                      {typeof item.count === 'number' && item.count > 0 && (
                        <span className="text-[11px] tabular-nums px-1.5 py-0.5 rounded-[2px] bg-[#FAFAF7] dark:bg-[#24221F] text-[#52664A] dark:text-[#78916C]">
                          {item.count}
                        </span>
                      )}
                    </NavLink>
                  );
                })}
              </nav>
            </div>

            <div className="pt-4 border-t border-[#DFE2DB] dark:border-[#302E29] space-y-2">
              <button
                onClick={() => {
                  setMenuOpen(false);
                  window.dispatchEvent(new Event(TUTORIAL_OPEN_EVENT));
                }}
                className="w-full flex items-center gap-2.5 px-3 py-2.5 rounded-[3px] text-xs font-sans font-medium text-[#52664A] dark:text-[#78916C] bg-[#FAFAF7] dark:bg-[#24221F] border border-[#DFE2DB] dark:border-[#302E29] cursor-pointer"
              >
                <BookOpen className="w-4 h-4" />
                <span>Wardrobe Guide</span>
              </button>

              <button
                onClick={handleLogout}
                className="w-full flex items-center gap-2.5 px-3 py-2.5 rounded-[3px] text-xs font-sans font-medium text-[#52664A] dark:text-[#78916C] hover:bg-[#FAFAF7] dark:hover:bg-[#24221F] cursor-pointer"
              >
                <LogOut className="w-4 h-4" />
                <span>Sign Out</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
};
