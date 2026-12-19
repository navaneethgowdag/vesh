import React, { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { AlertCircle } from 'lucide-react';
import { GoogleSignInButton } from '../components/auth/GoogleSignInButton';
import { TailorBirdLogo } from '../components/brand/TailorBirdLogo';

export const Signup: React.FC = () => {
  const navigate = useNavigate();
  const [displayedError, setFormError] = useState('');

  return (
    <div className="min-h-screen bg-[#F5F1E8] dark:bg-[#171A18] grid grid-cols-1 lg:grid-cols-12 transition-colors duration-200">
      {/* Desktop Left Editorial Wardrobe Panel */}
      <div className="hidden lg:flex lg:col-span-5 bg-[#EBD386] dark:bg-[#23483E] text-[#232923] dark:text-[#F5F1E8] p-12 xl:p-14 flex-col justify-between">
        <TailorBirdLogo size="md" onClick={() => navigate('/')} />

        <div className="space-y-7 max-w-md my-auto">
          <h1 className="font-condensed text-6xl xl:text-7xl font-bold leading-[0.95] tracking-tight">
            A better wardrobe starts here.
          </h1>
          <div className="aspect-[16/10] rounded-[4px] overflow-hidden bg-[#EFEAE0] border border-[#232923]/15">
            <img
              src="https://images.unsplash.com/photo-1558769132-cb1aea458c5e?auto=format&fit=crop&w=1000&q=80"
              alt="Organized clothing collection"
              className="w-full h-full object-cover"
              loading="eager"
            />
          </div>
          <p className="text-sm text-[#232923]/85 dark:text-[#F5F1E8]/85 leading-relaxed">
            Organize the clothes you own, receive outfit combinations, and plan every week.
          </p>
        </div>

        <p className="text-xs text-[#232923]/70 dark:text-[#F5F1E8]/75">
          TailorBird · Personal Wardrobe Studio
        </p>
      </div>

      {/* Right Column: Registration Form */}
      <div className="lg:col-span-7 flex flex-col justify-between py-8 px-4 sm:px-8 lg:px-14">
        <div className="max-w-md w-full mx-auto flex items-center justify-between lg:justify-end">
          <div className="lg:hidden">
            <TailorBirdLogo size="sm" onClick={() => navigate('/')} />
          </div>
          <Link
            to="/"
            className="text-xs font-sans font-medium text-[#656A63] dark:text-[#A3ABA5] hover:text-[#232923] dark:hover:text-[#F5F1E8] min-h-[44px] inline-flex items-center"
          >
            Back to Home
          </Link>
        </div>

        <div className="sm:mx-auto sm:w-full sm:max-w-md my-auto py-4">
          <div className="mb-5">
            <h2 className="lg:hidden font-condensed text-4xl font-bold text-[#232923] dark:text-[#F5F1E8] tracking-tight leading-none mb-2">
              A better wardrobe starts here.
            </h2>
            <h2 className="hidden lg:block text-2xl font-sans font-semibold text-[#232923] dark:text-[#F5F1E8] tracking-tight">
              Create your account
            </h2>
            <p className="mt-1 text-sm text-[#656A63] dark:text-[#A3ABA5] font-sans">
              Continue with Google, then create a TailorBird password and set up your profile.
            </p>
          </div>

          <div className="bg-[#FFFFFF] dark:bg-[#1F2421] py-7 px-6 sm:px-8 rounded-[4px] border border-[#DDD8CC] dark:border-[#343B36] space-y-5">
            {displayedError && (
              <div className="p-3.5 rounded-[2px] bg-[#B44D4D]/10 border border-[#B44D4D]/30 flex items-start gap-2.5 text-xs text-[#B44D4D] dark:text-rose-300">
                <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
                <span>{displayedError}</span>
              </div>
            )}

            {/* Social Sign Up */}
            <GoogleSignInButton
              label="Sign up with Google"
              destination="/onboarding"
              action="signup"
              onError={(msg) => setFormError(msg)}
            />

            <div className="pt-3 border-t border-[#DDD8CC] dark:border-[#343B36] text-center">
              <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] font-sans">
                Already have an account?{' '}
                <Link
                  to="/login"
                  className="text-[#23483E] dark:text-[#79A896] hover:underline font-semibold ml-1"
                >
                  Sign In &rarr;
                </Link>
              </p>
            </div>
          </div>
        </div>

        <div className="max-w-md w-full mx-auto text-center lg:text-left text-xs font-sans text-[#656A63] dark:text-[#A3ABA5] mt-4">
          TailorBird · Personal Wardrobe Planner
        </div>
      </div>
    </div>
  );
};

export default Signup;
