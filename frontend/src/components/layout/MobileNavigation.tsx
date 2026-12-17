import React from 'react';
import { NavLink } from 'react-router-dom';
import { SunMedium, Shirt, CalendarDays, Bookmark, User as UserIcon } from 'lucide-react';
import { cn } from '../../utils/cn';

export const MobileNavigation: React.FC = () => {
  const navItems = [
    { name: 'Daily Fit', path: '/daily-fit', icon: SunMedium },
    { name: 'Wardrobe', path: '/wardrobe', icon: Shirt },
    { name: 'Planner', path: '/planner', icon: CalendarDays },
    { name: 'Saved', path: '/saved', icon: Bookmark },
    { name: 'Account', path: '/account', icon: UserIcon },
  ];

  return (
    <nav
      aria-label="Mobile Navigation"
      className="fixed bottom-0 inset-x-0 z-30 lg:hidden bg-[#F5F1E8]/95 dark:bg-[#171A18]/95 backdrop-blur-md border-t border-[#DDD8CC] dark:border-[#343B36] flex items-stretch justify-around transition-colors h-16 pb-safe"
    >
      {navItems.map((item) => {
        const Icon = item.icon;
        return (
          <NavLink
            key={item.path}
            to={item.path}
            className={({ isActive }) =>
              cn(
                'flex-1 flex flex-col items-center justify-center min-h-[48px] py-1.5 px-1 transition-all duration-150 select-none focus:outline-none relative',
                isActive
                  ? 'text-[#23483E] dark:text-[#79A896] font-semibold'
                  : 'text-[#656A63] dark:text-[#A3ABA5] hover:text-[#232923] dark:hover:text-[#F5F1E8]'
              )
            }
          >
            {({ isActive }) => (
              <>
                <Icon
                  className={cn(
                    'w-5 h-5 mb-1 transition-transform duration-150',
                    isActive ? 'scale-105 stroke-[2]' : 'stroke-[1.6]'
                  )}
                />
                <span className="text-[11px] font-medium leading-none tracking-tight font-sans">
                  {item.name}
                </span>
                {isActive && (
                  <span className="absolute bottom-1 w-4 h-0.5 rounded-full bg-[#23483E] dark:bg-[#79A896]" />
                )}
              </>
            )}
          </NavLink>
        );
      })}
    </nav>
  );
};
