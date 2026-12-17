import React from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import {
  Home,
  SunMedium,
  Shirt,
  Calendar as CalendarIcon,
  CalendarDays,
  BarChart2,
  Layers,
  Crown,
  User as UserIcon,
  Settings,
  LogOut,
  BookOpen,
} from 'lucide-react';
import { useApp, useCurrentUser } from '../../context/AppContext';
import { Avatar } from '../ui/Avatar';
import { TailorBirdLogo } from '../brand/TailorBirdLogo';
import { cn } from '../../utils/cn';
import { TUTORIAL_OPEN_EVENT } from '../tutorial/WardrobeTutorialModal';

export const Sidebar: React.FC = () => {
  const { wardrobe, logout, showToast } = useApp();
  const currentUser = useCurrentUser();
  const navigate = useNavigate();

  const mainNavItems: Array<{
    name: string;
    path: string;
    icon: React.ComponentType<{ className?: string }>;
    count?: number;
  }> = [
    { name: 'Home', path: '/home', icon: Home },
    { name: 'Daily Fit', path: '/daily-fit', icon: SunMedium },
    { name: 'My Wardrobe', path: '/wardrobe', icon: Shirt, count: wardrobe.length },
    { name: 'Occasion Vault', path: '/vault', icon: Crown },
    { name: 'Calendar', path: '/calendar', icon: CalendarIcon },
    { name: 'Weekly Planner', path: '/planner', icon: CalendarDays },
    { name: 'Wardrobe Insights', path: '/insights', icon: BarChart2 },
    { name: 'Wardrobe Gap', path: '/wardrobe-gap', icon: Layers },
  ];

  const accountNavItems = [
    { name: 'Profile', path: '/profile', icon: UserIcon },
    { name: 'Settings', path: '/settings', icon: Settings },
  ];

  const openTutorial = () => {
    window.dispatchEvent(new Event(TUTORIAL_OPEN_EVENT));
  };

  const handleLogout = async (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    try {
      await logout();
      showToast('Signed out of TailorBird', 'info');
      navigate('/login');
    } catch {
      navigate('/login');
    }
  };

  return (
    <aside className="hidden lg:flex flex-col w-60 xl:w-64 h-screen sticky top-0 bg-[#FFFFFF] dark:bg-[#1C1B18] border-r border-[#DEDDD7] dark:border-[#302E29] px-4 py-6 justify-between select-none transition-colors">
      {/* Brand Header & Nav */}
      <div className="flex flex-col flex-1 overflow-y-auto no-scrollbar">
        {/* Brand Header */}
        <div className="px-2 py-1 mb-7">
          <TailorBirdLogo size="md" onClick={() => navigate('/home')} />
        </div>

        {/* Main Navigation Section */}
        <div className="mb-6">
          <p className="px-3 mb-2 text-[11px] font-semibold tracking-wide text-[#73736D] dark:text-[#A3A098]">
            Wardrobe
          </p>
          <nav className="space-y-0.5">
            {mainNavItems.map((item) => {
              const Icon = item.icon;

              return (
                <NavLink
                  key={item.path}
                  to={item.path}
                  className={({ isActive }) =>
                    cn(
                      'group flex items-center justify-between px-3 py-2 min-h-[38px] rounded-[3px] text-[13px] font-sans transition-all duration-150',
                      isActive
                        ? 'bg-[#EDEBE6] dark:bg-[#2A2824] text-[#222321] dark:text-[#F2EFE9] font-semibold border-l-2 border-[#626B54] dark:border-[#8C967B]'
                        : 'text-[#73736D] dark:text-[#A3A098] font-medium hover:text-[#222321] dark:hover:text-[#F2EFE9] hover:bg-[#F7F6F2] dark:hover:bg-[#24221F]'
                    )
                  }
                >
                  {({ isActive }) => (
                    <>
                      <div className="flex items-center gap-3">
                        <Icon
                          className={cn(
                            'w-4 h-4 transition-colors duration-150',
                            isActive
                              ? 'text-[#626B54] dark:text-[#8C967B]'
                              : 'text-[#73736D] dark:text-[#A3A098] group-hover:text-[#222321] dark:group-hover:text-[#F2EFE9]'
                          )}
                        />
                        <span>{item.name}</span>
                      </div>

                      <div className="flex items-center gap-1.5">
                        {typeof item.count === 'number' && item.count > 0 && (
                          <span
                            className={cn(
                              'text-[11px] tabular-nums px-2 py-0.5 rounded-[2px] font-medium',
                              isActive
                                ? 'bg-[#FFFFFF] dark:bg-[#171614] text-[#222321] dark:text-[#F2EFE9]'
                                : 'bg-[#F7F6F2] dark:bg-[#24221F] text-[#73736D] dark:text-[#A3A098]'
                            )}
                          >
                            {item.count}
                          </span>
                        )}
                      </div>
                    </>
                  )}
                </NavLink>
              );
            })}
          </nav>
        </div>

        {/* Account Navigation Section */}
        <div>
          <p className="px-3 mb-2 text-[11px] font-semibold tracking-wide text-[#73736D] dark:text-[#A3A098]">
            Account
          </p>
          <nav className="space-y-0.5">
            {accountNavItems.map((item) => {
              const Icon = item.icon;

              return (
                <NavLink
                  key={item.path}
                  to={item.path}
                  className={({ isActive }) =>
                    cn(
                      'group flex items-center justify-between px-3 py-2 min-h-[38px] rounded-[3px] text-[13px] font-sans transition-all duration-150',
                      isActive
                        ? 'bg-[#EDEBE6] dark:bg-[#2A2824] text-[#222321] dark:text-[#F2EFE9] font-semibold border-l-2 border-[#626B54] dark:border-[#8C967B]'
                        : 'text-[#73736D] dark:text-[#A3A098] font-medium hover:text-[#222321] dark:hover:text-[#F2EFE9] hover:bg-[#F7F6F2] dark:hover:bg-[#24221F]'
                    )
                  }
                >
                  {({ isActive }) => (
                    <div className="flex items-center gap-3">
                      <Icon
                        className={cn(
                          'w-4 h-4 transition-colors duration-150',
                          isActive
                            ? 'text-[#626B54] dark:text-[#8C967B]'
                            : 'text-[#73736D] dark:text-[#A3A098] group-hover:text-[#222321] dark:group-hover:text-[#F2EFE9]'
                        )}
                      />
                      <span>{item.name}</span>
                    </div>
                  )}
                </NavLink>
              );
            })}
          </nav>

          <button
            onClick={openTutorial}
            className="mt-3 w-full flex items-center gap-3 px-3 py-2 min-h-[38px] rounded-[3px] text-[13px] font-sans font-medium text-[#626B54] dark:text-[#8C967B] bg-[#F7F6F2] dark:bg-[#24221F] border border-[#DEDDD7] dark:border-[#302E29] hover:border-[#626B54] dark:hover:border-[#8C967B] transition-colors duration-150 cursor-pointer"
          >
            <BookOpen className="w-4 h-4 shrink-0" />
            <span>Wardrobe Guide</span>
          </button>
        </div>
      </div>

      {/* User Card at Bottom */}
      <div className="pt-4 border-t border-[#DEDDD7] dark:border-[#302E29]">
        <div className="flex items-center justify-between p-2 rounded-[3px] hover:bg-[#F7F6F2] dark:hover:bg-[#24221F] transition-colors group">
          <div
            onClick={() => navigate('/profile')}
            className="flex items-center gap-3 cursor-pointer min-w-0 flex-1"
          >
            <Avatar src={currentUser.avatar} alt={currentUser.name} size="md" isVerified={currentUser.isVerified} />
            <div className="flex-1 min-w-0">
              <p className="text-sm font-semibold text-[#222321] dark:text-[#F2EFE9] truncate">
                {currentUser.name}
              </p>
              <p className="text-xs text-[#73736D] dark:text-[#A3A098] truncate">
                @{currentUser.username}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-1">
            <button
              onClick={handleLogout}
              title="Log Out of TailorBird"
              aria-label="Log Out"
              className="p-2 text-[#73736D] dark:text-[#A3A098] hover:text-[#713D46] dark:hover:text-[#B3747D] rounded-[2px] hover:bg-[#EDEBE6] dark:hover:bg-[#2A2824] transition-colors cursor-pointer"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>
    </aside>
  );
};
