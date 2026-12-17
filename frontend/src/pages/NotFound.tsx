import React from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowLeft, Home, Compass } from 'lucide-react';
import { Button } from '../components/ui/Button';
import { TailorBirdLogo } from '../components/brand/TailorBirdLogo';

export const NotFound: React.FC = () => {
  const navigate = useNavigate();

  return (
    <div className="min-h-screen bg-[#F5F1E8] dark:bg-[#161218] text-[#232923] dark:text-[#F5F1E8] flex flex-col justify-between p-6 sm:p-12 transition-colors duration-200">
      {/* Top Bar */}
      <header className="flex items-center justify-between max-w-6xl mx-auto w-full">
        <TailorBirdLogo size="sm" onClick={() => navigate('/daily-fit')} />
      </header>

      {/* Main Content */}
      <main className="max-w-xl mx-auto w-full text-center py-12">
        <h1 className="text-7xl sm:text-8xl font-sans font-extrabold text-[#232923] dark:text-[#F5F1E8] mb-2">
          404
        </h1>

        <h2 className="text-2xl sm:text-3xl font-sans font-bold text-[#232923] dark:text-[#F5F1E8] mb-3">
          Page not found
        </h2>

        <p className="text-sm text-[#656A63] dark:text-[#A3ABA5] leading-relaxed max-w-md mx-auto mb-8 font-sans">
          The page you are looking for does not exist or has been moved.
        </p>

        <div className="flex flex-col sm:flex-row items-center justify-center gap-3">
          <Button
            variant="primary"
            size="lg"
            onClick={() => navigate('/daily-fit')}
            className="rounded-[2px] bg-[#23483E] hover:bg-[#5E2F3A] text-white font-sans text-xs font-semibold uppercase tracking-[0.12em]"
            icon={<Home className="w-3.5 h-3.5" />}
          >
            Go Home
          </Button>
          <Button
            variant="outline"
            size="lg"
            onClick={() => navigate('/wardrobe')}
            className="rounded-[2px] font-sans text-xs font-semibold uppercase tracking-[0.12em]"
            icon={<Compass className="w-3.5 h-3.5" />}
          >
            My Wardrobe
          </Button>
          <Button
            variant="ghost"
            size="lg"
            onClick={() => navigate(-1)}
            className="rounded-[2px] font-sans text-xs font-semibold uppercase tracking-[0.12em]"
            icon={<ArrowLeft className="w-3.5 h-3.5" />}
          >
            Go Back
          </Button>
        </div>
      </main>

      {/* Footer */}
      <footer className="text-center text-xs font-sans text-[#656A63] dark:text-[#A3ABA5] max-w-6xl mx-auto w-full pt-8 border-t border-[#DDD8CC] dark:border-[#343B36]">
        TailorBird
      </footer>
    </div>
  );
};

export default NotFound;
