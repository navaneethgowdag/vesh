import React, { useState } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import {
  Sun,
  Moon,
  Bell,
  Loader2,
  CloudSun,
  CloudRain,
  CloudSnow,
  CloudLightning,
  Cloud,
  Menu,
  X,
  Crown,
  Calendar as CalendarIcon,
  BarChart2,
  Layers,
  Search,
  Settings,
  BookOpen,
  LogOut,
  Home,
  Sparkles,
  Shirt,
  CalendarDays,
} from 'lucide-react';
import { useApp, useCurrentUser } from '../../context/AppContext';
import { useTheme } from '../../context/ThemeContext';
import { Avatar } from '../ui/Avatar';
import { TUTORIAL_OPEN_EVENT } from '../tutorial/WardrobeTutorialModal';
import { cn } from '../../utils/cn';

const renderWeatherIcon = (iconName: string) => {
  const iconClass = 'w-3.5 h-3.5 text-[#743C49] dark:text-[#D5A6A0]';
  if (iconName === 'sun') return <Sun className={iconClass} />;
  if (iconName === 'cloud-sun') return <CloudSun className={iconClass} />;
  if (iconName === 'cloud-rain') return <CloudRain className={iconClass} />;
  if (iconName === 'cloud-snow') return <CloudSnow className={iconClass} />;
  if (iconName === 'cloud-lightning') return <CloudLightning className={iconClass} />;
  if (iconName === 'cloud') return <Cloud className={iconClass} />;
  return <CloudSun className={iconClass} />;
};

export const TopBar: React.FC = () => {
  const { unreadNotifsCount, weather, weatherStatus, isWeatherLoading, wardrobe, logout, showToast } = useApp();
  const { resolvedTheme, toggleTheme } = useTheme();
  const currentUser = useCurrentUser();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);

  const drawerLinks = [
    { name: 'Home', path: '/home', icon: Home },
    { name: 'Daily Fit', path: '/daily-fit', icon: Sparkles },
    { name: 'My Wardrobe', path: '/wardrobe', icon: Shirt, count: wardrobe.length },
    { name: 'Weekly Planner', path: '/planner', icon: CalendarDays },
    { name: 'Occasion Vault', path: '/vault', icon: Crown },
    { name: 'Calendar', path: '/calendar', icon: CalendarIcon },
    { name: 'Wardrobe Insights', path: '/insights', icon: BarChart2 },
    { name: 'Wardrobe Gap & Stylist', path: '/wardrobe-gap', icon: Layers },
    { name: 'Discover People', path: '/discover', icon: Search },
    { name: 'Notifications', path: '/notifications', icon: Bell, count: unreadNotifsCount },
    { name: 'Settings & Preferences', path: '/settings', icon: Settings },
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
      <header className="lg:hidden sticky top-0 z-30 bg-[#FFFFFF]/95 dark:bg-[#1A151C]/95 backdrop-blur-md border-b border-[#DCD4CC] dark:border-[#392F3E] px-3.5 py-2.5 flex items-center justify-between transition-colors">
        {/* Brand */}
        <div
          onClick={() => navigate('/home')}
          className="flex items-center gap-2 cursor-pointer group"
        >
          <div className="w-8 h-8 rounded-[2px] bg-[#29202B] dark:bg-[#F3EEE8] flex items-center justify-center text-[#FFFFFF] dark:text-[#29202B] font-serif font-bold text-sm shadow-xs">
            T
          </div>
          <span className="text-lg font-bold tracking-tight text-[#29202B] dark:text-[#F3EEE8] font-serif">
            TailorBird
          </span>
        </div>

        {/* Right Actions (no duplicate Profile button; Profile lives in MobileNavigation) */}
        <div className="flex items-center gap-1">
          {/* Compact Weather chip */}
          <button
            onClick={() => navigate('/daily-fit')}
            className="flex items-center gap-1 h-9 bg-[#F3EEE8] dark:bg-[#241D27] text-[#29202B] dark:text-[#F3EEE8] px-2.5 rounded-[2px] text-xs font-medium border border-[#DCD4CC] dark:border-[#392F3E] cursor-pointer"
            aria-label="Weather"
          >
            {isWeatherLoading ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin text-[#6D7068]" />
            ) : weather.city && weatherStatus === 'available' ? (
              <>
                {renderWeatherIcon(weather.icon)}
                <span className="font-mono text-[11px] font-semibold">{weather.temp}°C</span>
              </>
            ) : (
              <CloudSun className="w-3.5 h-3.5 text-[#743C49] dark:text-[#D5A6A0]" />
            )}
          </button>

          {/* Theme Toggle */}
          <button
            onClick={toggleTheme}
            className="w-9 h-9 rounded-[2px] flex items-center justify-center text-[#50564E] dark:text-[#A3ABA0] hover:bg-[#F3EEE8] dark:hover:bg-[#241D27] transition-colors cursor-pointer"
            aria-label="Toggle Theme"
          >
            {resolvedTheme === 'dark' ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
          </button>

          {/* Notification Bell */}
          <button
            onClick={() => navigate('/notifications')}
            className="relative w-9 h-9 rounded-[2px] flex items-center justify-center text-[#50564E] dark:text-[#A3ABA0] hover:bg-[#F3EEE8] dark:hover:bg-[#241D27] transition-colors cursor-pointer"
            aria-label="Notifications"
          >
            <Bell className="w-4 h-4" />
            {unreadNotifsCount > 0 && (
              <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-rose-500 ring-2 ring-white dark:ring-[#1A151C]" />
            )}
          </button>

          {/* All Options Mobile Drawer Trigger */}
          <button
            onClick={() => setMenuOpen(true)}
            className="w-9 h-9 rounded-[2px] flex items-center justify-center text-[#29202B] dark:text-[#F3EEE8] bg-[#FAF6F0] dark:bg-[#241D27] border border-[#DCD4CC] dark:border-[#392F3E] cursor-pointer"
            aria-label="Open Navigation Menu"
          >
            <Menu className="w-4 h-4" />
          </button>
        </div>
      </header>

      {/* Mobile Slide-Over Wardrobe Menu Drawer */}
      {menuOpen && (
        <div
          className="fixed inset-0 z-50 lg:hidden bg-[#29202B]/50 dark:bg-black/65 backdrop-blur-xs flex justify-end"
          onClick={() => setMenuOpen(false)}
        >
          <div
            className="w-72 max-w-[85vw] h-full bg-white dark:bg-[#1A151C] border-l border-[#DCD4CC] dark:border-[#392F3E] flex flex-col justify-between p-4 overflow-y-auto shadow-soft-xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="space-y-4">
              <div className="flex items-center justify-between pb-3 border-b border-[#DCD4CC] dark:border-[#392F3E]">
                <div className="flex items-center gap-2.5 min-w-0">
                  <Avatar src={currentUser.avatar} alt={currentUser.name} size="sm" />
                  <div className="min-w-0">
                    <p className="text-xs font-semibold text-[#29202B] dark:text-[#F3EEE8] truncate">
                      {currentUser.name}
                    </p>
                    <p className="text-[10px] font-mono text-[#6D7068] dark:text-[#A89E9B] truncate">
                      @{currentUser.username}
                    </p>
                  </div>
                </div>
                <button
                  onClick={() => setMenuOpen(false)}
                  aria-label="Close Menu"
                  className="p-1.5 rounded-[2px] text-[#6D7068] hover:text-[#29202B] dark:hover:text-[#F3EEE8] cursor-pointer"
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
                            ? 'bg-[#29202B] dark:bg-[#F3EEE8] text-white dark:text-[#29202B] font-semibold'
                            : 'text-[#6D7068] dark:text-[#A89E9B] hover:bg-[#FAF6F0] dark:hover:bg-[#241D27] hover:text-[#29202B] dark:hover:text-[#F3EEE8]'
                        )
                      }
                    >
                      <span className="flex items-center gap-2.5">
                        <Icon className="w-4 h-4" />
                        <span>{item.name}</span>
                      </span>
                      {typeof item.count === 'number' && item.count > 0 && (
                        <span className="text-[10px] font-mono px-1.5 py-0.5 rounded-[2px] bg-[#F3EEE8] dark:bg-[#241D27] text-[#743C49] dark:text-[#D5A6A0]">
                          {item.count}
                        </span>
                      )}
                    </NavLink>
                  );
                })}
              </nav>
            </div>

            <div className="pt-4 border-t border-[#DCD4CC] dark:border-[#392F3E] space-y-2">
              <button
                onClick={() => {
                  setMenuOpen(false);
                  window.dispatchEvent(new Event(TUTORIAL_OPEN_EVENT));
                }}
                className="w-full flex items-center gap-2.5 px-3 py-2.5 rounded-[3px] text-xs font-sans font-medium text-[#743C49] dark:text-[#D5A6A0] bg-[#FAF6F0] dark:bg-[#241D27] border border-[#DCD4CC] dark:border-[#392F3E] cursor-pointer"
              >
                <BookOpen className="w-4 h-4" />
                <span>Wardrobe Guide</span>
              </button>

              <button
                onClick={handleLogout}
                className="w-full flex items-center gap-2.5 px-3 py-2.5 rounded-[3px] text-xs font-sans font-medium text-[#A33D42] dark:text-rose-300 hover:bg-[#FAF6F0] dark:hover:bg-[#241D27] cursor-pointer"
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
