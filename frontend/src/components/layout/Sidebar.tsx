import React from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import {
  SunMedium,
  Shirt,
  Bookmark,
  Calendar as CalendarIcon,
  CalendarDays,
  BarChart2,
  MessageSquare,
  ShoppingBag,
  Shield,
  User as UserIcon,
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

  const wardrobeNavItems: Array<{
    name: string;
    path: string;
    icon: React.ComponentType<{ className?: string }>;
    count?: number;
  }> = [
    { name: 'Daily Fit', path: '/daily-fit', icon: SunMedium },
    { name: 'My Wardrobe', path: '/wardrobe', icon: Shirt, count: wardrobe.length },
    { name: 'Saved Collection', path: '/saved', icon: Bookmark },
    { name: 'Occasion Vault', path: '/vault', icon: Shield },
  ];

  const planningNavItems = [
    { name: 'Calendar', path: '/calendar', icon: CalendarIcon },
    { name: 'Weekly Planner', path: '/planner', icon: CalendarDays },
  ];

  const discoverNavItems = [
    { name: 'Wardrobe Insights', path: '/insights', icon: BarChart2 },
    { name: 'Ask Stylist', path: '/ask-stylist', icon: MessageSquare },
    { name: 'Shopping Discovery', path: '/shopping-discovery', icon: ShoppingBag },
  ];

  const accountNavItems = [
    { name: 'My Account', path: '/account', icon: UserIcon },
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
    <aside className="hidden lg:flex flex-col w-60 xl:w-64 h-screen sticky top-0 bg-[#F5F1E8] dark:bg-[#1C1B18] border-r border-[#DDD8CC] dark:border-[#343B36] px-4 py-6 justify-between select-none transition-colors">
      {/* Brand Header & Nav */}
      <div className="flex flex-col flex-1 overflow-y-auto no-scrollbar">
        {/* Brand Header */}
        <div className="px-2 py-1 mb-6">
          <TailorBirdLogo size="md" onClick={() => navigate('/daily-fit')} />
        </div>

        {/* Wardrobe Section */}
        <div className="mb-5">
          <p className="px-3 mb-1.5 text-[11px] font-semibold text-[#656A63] dark:text-[#A3ABA5]">
            Wardrobe
          </p>
          <nav className="space-y-0.5">
            {wardrobeNavItems.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.path}
                  to={item.path}
                  className={({ isActive }) =>
                    cn(
                      'group flex items-center justify-between px-3 py-2 min-h-[38px] rounded-[3px] text-[13px] font-sans transition-all duration-150',
                      isActive
                        ? 'bg-[#EBD386] dark:bg-[#23483E] text-[#232923] dark:text-[#F5F1E8] font-semibold border-l-2 border-[#23483E] dark:border-[#EBD386]'
                        : 'text-[#656A63] dark:text-[#A3ABA5] font-medium hover:text-[#232923] dark:hover:text-[#F5F1E8] hover:bg-[#EDE7DA] dark:hover:bg-[#262C28]'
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
                              ? 'text-[#23483E] dark:text-[#79A896]'
                              : 'text-[#656A63] dark:text-[#A3ABA5] group-hover:text-[#232923] dark:group-hover:text-[#F5F1E8]'
                          )}
                        />
                        <span>{item.name}</span>
                      </div>
                      {typeof item.count === 'number' && item.count > 0 && (
                        <span
                          className={cn(
                            'text-[11px] tabular-nums px-2 py-0.5 rounded-[2px] font-medium',
                            isActive
                              ? 'bg-[#F5F1E8] dark:bg-[#171A18] text-[#232923] dark:text-[#F5F1E8]'
                              : 'bg-[#EDE7DA] dark:bg-[#262C28] text-[#656A63] dark:text-[#A3ABA5]'
                          )}
                        >
                          {item.count}
                        </span>
                      )}
                    </>
                  )}
                </NavLink>
              );
            })}
          </nav>
        </div>

        {/* Planning Section */}
        <div className="mb-5">
          <p className="px-3 mb-1.5 text-[11px] font-semibold text-[#656A63] dark:text-[#A3ABA5]">
            Planning
          </p>
          <nav className="space-y-0.5">
            {planningNavItems.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.path}
                  to={item.path}
                  className={({ isActive }) =>
                    cn(
                      'group flex items-center gap-3 px-3 py-2 min-h-[38px] rounded-[3px] text-[13px] font-sans transition-all duration-150',
                      isActive
                        ? 'bg-[#EBD386] dark:bg-[#23483E] text-[#232923] dark:text-[#F5F1E8] font-semibold border-l-2 border-[#23483E] dark:border-[#EBD386]'
                        : 'text-[#656A63] dark:text-[#A3ABA5] font-medium hover:text-[#232923] dark:hover:text-[#F5F1E8] hover:bg-[#EDE7DA] dark:hover:bg-[#262C28]'
                    )
                  }
                >
                  {({ isActive }) => (
                    <>
                      <Icon
                        className={cn(
                          'w-4 h-4 transition-colors duration-150',
                          isActive
                            ? 'text-[#23483E] dark:text-[#79A896]'
                            : 'text-[#656A63] dark:text-[#A3ABA5] group-hover:text-[#232923] dark:group-hover:text-[#F5F1E8]'
                        )}
                      />
                      <span>{item.name}</span>
                    </>
                  )}
                </NavLink>
              );
            })}
          </nav>
        </div>

        {/* Style & Discovery Section */}
        <div className="mb-5">
          <p className="px-3 mb-1.5 text-[11px] font-semibold text-[#656A63] dark:text-[#A3ABA5]">
            Style &amp; Discovery
          </p>
          <nav className="space-y-0.5">
            {discoverNavItems.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.path}
                  to={item.path}
                  className={({ isActive }) =>
                    cn(
                      'group flex items-center gap-3 px-3 py-2 min-h-[38px] rounded-[3px] text-[13px] font-sans transition-all duration-150',
                      isActive
                        ? 'bg-[#EBD386] dark:bg-[#23483E] text-[#232923] dark:text-[#F5F1E8] font-semibold border-l-2 border-[#23483E] dark:border-[#EBD386]'
                        : 'text-[#656A63] dark:text-[#A3ABA5] font-medium hover:text-[#232923] dark:hover:text-[#F5F1E8] hover:bg-[#EDE7DA] dark:hover:bg-[#262C28]'
                    )
                  }
                >
                  {({ isActive }) => (
                    <>
                      <Icon
                        className={cn(
                          'w-4 h-4 transition-colors duration-150',
                          isActive
                            ? 'text-[#23483E] dark:text-[#79A896]'
                            : 'text-[#656A63] dark:text-[#A3ABA5] group-hover:text-[#232923] dark:group-hover:text-[#F5F1E8]'
                        )}
                      />
                      <span>{item.name}</span>
                    </>
                  )}
                </NavLink>
              );
            })}
          </nav>
        </div>

        {/* Account Navigation Section */}
        <div>
          <p className="px-3 mb-1.5 text-[11px] font-semibold text-[#656A63] dark:text-[#A3ABA5]">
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
                        ? 'bg-[#EBD386] dark:bg-[#23483E] text-[#232923] dark:text-[#F5F1E8] font-semibold border-l-2 border-[#23483E] dark:border-[#EBD386]'
                        : 'text-[#656A63] dark:text-[#A3ABA5] font-medium hover:text-[#232923] dark:hover:text-[#F5F1E8] hover:bg-[#EDE7DA] dark:hover:bg-[#262C28]'
                    )
                  }
                >
                  {({ isActive }) => (
                    <div className="flex items-center gap-3">
                      <Icon
                        className={cn(
                          'w-4 h-4 transition-colors duration-150',
                          isActive
                            ? 'text-[#23483E] dark:text-[#79A896]'
                            : 'text-[#656A63] dark:text-[#A3ABA5] group-hover:text-[#232923] dark:group-hover:text-[#F5F1E8]'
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
            className="mt-2 w-full flex items-center gap-3 px-3 py-2 min-h-[38px] rounded-[3px] text-[13px] font-sans font-medium text-[#23483E] dark:text-[#F5F1E8] bg-[#DCE7E2] dark:bg-[#1D3830] border border-[#DDD8CC] dark:border-[#343B36] hover:border-[#23483E] dark:hover:border-[#EBD386] transition-colors duration-150 cursor-pointer"
          >
            <BookOpen className="w-4 h-4 shrink-0" />
            <span>Wardrobe Guide</span>
          </button>
        </div>
      </div>

      {/* User Card at Bottom */}
      <div className="pt-4 border-t border-[#DDD8CC] dark:border-[#343B36]">
        <div className="flex items-center justify-between p-2 rounded-[3px] hover:bg-[#EDE7DA] dark:hover:bg-[#262C28] transition-colors group">
          <div
            onClick={() => navigate('/account')}
            className="flex items-center gap-3 cursor-pointer min-w-0 flex-1"
          >
            <Avatar src={currentUser.avatar} alt={currentUser.name} size="md" isVerified={currentUser.isVerified} />
            <div className="flex-1 min-w-0">
              <p className="text-sm font-semibold text-[#232923] dark:text-[#F5F1E8] truncate">
                {currentUser.name}
              </p>
              <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] truncate">
                @{currentUser.username}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-1">
            <button
              onClick={handleLogout}
              title="Log Out of TailorBird"
              aria-label="Log Out"
              className="p-2 text-[#656A63] dark:text-[#A3ABA5] hover:text-[#23483E] dark:hover:text-[#79A896] rounded-[2px] hover:bg-[#EFEAE0] dark:hover:bg-[#2A2824] transition-colors cursor-pointer"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>
    </aside>
  );
};
