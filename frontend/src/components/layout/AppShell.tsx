import React, { ReactNode, useState, useEffect } from 'react';
import { Sidebar } from './Sidebar';
import { TopBar } from './TopBar';
import { MobileNavigation } from './MobileNavigation';
import { RightSidebar } from './RightSidebar';
import { ToastContainer } from '../ui/ToastContainer';
import { BatchProgressDock } from '../wardrobe/BatchProgressDock';
import {
  WardrobeTutorialModal,
  TUTORIAL_STORAGE_KEY,
  TUTORIAL_OPEN_EVENT,
} from '../tutorial/WardrobeTutorialModal';
import { schedulePriorityPrefetch } from '../../utils/routePrefetch';

interface AppShellProps {
  children: ReactNode;
  showRightSidebar?: boolean;
  wide?: boolean;
}

export const AppShell: React.FC<AppShellProps> = ({
  children,
  showRightSidebar = false,
  wide = false,
}) => {
  const [tutorialOpen, setTutorialOpen] = useState(false);

  useEffect(() => {
    return schedulePriorityPrefetch();
  }, []);

  useEffect(() => {
    try {
      const done = localStorage.getItem(TUTORIAL_STORAGE_KEY);
      if (done !== 'true') {
        const timer = setTimeout(() => setTutorialOpen(true), 600);
        return () => clearTimeout(timer);
      }
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    const onOpen = () => setTutorialOpen(true);
    window.addEventListener(TUTORIAL_OPEN_EVENT, onOpen);
    return () => window.removeEventListener(TUTORIAL_OPEN_EVENT, onOpen);
  }, []);

  return (
    <div className="min-h-screen bg-[#F5F1E8] dark:bg-[#171A18] text-[#232923] dark:text-[#F5F1E8] flex flex-col antialiased transition-colors duration-200">
      {/* Top bar on Mobile / Tablet */}
      <TopBar />

      <div className="flex-1 flex w-full max-w-[1680px] mx-auto">
        {/* Left Sidebar on Desktop */}
        <Sidebar />

        {/* Main Content Area */}
        <main className="flex-1 min-w-0 pb-24 lg:pb-12 px-4 sm:px-8 lg:px-10 py-6 sm:py-8">
          <div className={wide ? 'max-w-[1440px] mx-auto' : 'max-w-[1200px] mx-auto'}>{children}</div>
        </main>

        {/* Right Sidebar on Desktop (if active for page) */}
        {showRightSidebar && <RightSidebar />}
      </div>

      {/* Bottom Navigation for Mobile */}
      <MobileNavigation />

      {/* Global Toast Alerts */}
      <ToastContainer />

      {/* Background Batch Upload Progress Dock */}
      <BatchProgressDock />

      {/* New User Wardrobe Tutorial */}
      <WardrobeTutorialModal isOpen={tutorialOpen} onClose={() => setTutorialOpen(false)} />
    </div>
  );
};
