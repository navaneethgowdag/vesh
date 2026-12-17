import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Lock, Eye, EyeOff, AlertCircle, ShieldCheck } from 'lucide-react';
import { Button } from '../components/ui/Button';
import { TailorBirdLogo } from '../components/brand/TailorBirdLogo';
import { useApp, useCurrentUser } from '../context/AppContext';
import { api } from '../services/api';
import { ONBOARDING_SESSION_KEY } from '../components/auth/ProtectedRoute';

export const CreatePassword: React.FC = () => {
  const navigate = useNavigate();
  const { refreshData, showToast, logout } = useApp();
  const currentUser = useCurrentUser();

  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (loading) return;
    setError(null);

    if (password.length < 8) {
      setError('Password must be at least 8 characters long.');
      return;
    }
    if (password !== confirmPassword) {
      setError('Passwords do not match.');
      return;
    }

    setLoading(true);
    try {
      await api.auth.updatePassword({ new_password: password });
      await refreshData(true);
      showToast('Password created successfully.', 'success');

      let onboardingActive = false;
      try {
        onboardingActive =
          sessionStorage.getItem(ONBOARDING_SESSION_KEY) === 'true' &&
          currentUser.onboarding_completed !== true;
      } catch {}

      navigate(onboardingActive ? '/onboarding' : '/daily-fit', { replace: true });
    } catch (err: any) {
      setError(err?.message || 'Could not save password. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#FAFAF7] dark:bg-[#171614] flex flex-col justify-between py-10 px-4 sm:px-6 lg:px-8 transition-colors duration-200">
      <div className="max-w-md w-full mx-auto flex items-center justify-between">
        <TailorBirdLogo size="md" />
        <button
          type="button"
          onClick={() => logout().then(() => navigate('/login', { replace: true }))}
          className="text-xs font-sans font-semibold uppercase tracking-[0.12em] text-[#747970] dark:text-[#A3A098] hover:text-[#20231F] dark:hover:text-[#FAFAF7] cursor-pointer"
        >
          Sign out
        </button>
      </div>

      <div className="sm:mx-auto sm:w-full sm:max-w-md my-auto py-8">
        <div className="text-center mb-8">
          <div className="w-12 h-12 rounded-full bg-[#52664A]/10 dark:bg-[#78916C]/15 text-[#52664A] dark:text-[#78916C] flex items-center justify-center mx-auto mb-4">
            <ShieldCheck className="w-6 h-6" />
          </div>
          <h1 className="text-2xl sm:text-3xl font-sans font-extrabold text-[#20231F] dark:text-[#FAFAF7] tracking-tight">
            Create your <span className="text-[#52664A] dark:text-[#78916C]">password</span>
          </h1>
          <p className="mt-2 text-xs sm:text-sm text-[#747970] dark:text-[#A3A098] font-sans">
            Set a password for <strong className="text-[#20231F] dark:text-[#FAFAF7]">{currentUser.email}</strong> to complete your account setup and sign in anytime.
          </p>
        </div>

        <div className="bg-[#FFFFFF] dark:bg-[#201E1B] py-8 px-6 sm:px-9 rounded-[4px] border border-[#DFE2DB] dark:border-[#302E29] shadow-sm space-y-5">
          {error && (
            <div className="p-3.5 rounded-[2px] bg-[#B44D4D]/10 border border-[#B44D4D]/30 flex items-start gap-2.5 text-xs text-[#B44D4D] dark:text-rose-300">
              <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-[10px] font-sans font-semibold uppercase tracking-[0.14em] text-[#747970] dark:text-[#A3A098] mb-1">
                New Password
              </label>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="At least 8 characters"
                  className="w-full bg-[#FAFAF7] dark:bg-[#171614] border border-[#DFE2DB] dark:border-[#302E29] rounded-[2px] pl-9 pr-10 py-2.5 min-h-[44px] text-sm text-[#20231F] dark:text-[#FAFAF7] focus:outline-none focus:border-[#52664A] focus:ring-1 focus:ring-[#52664A]"
                />
                <Lock className="w-4 h-4 text-[#747970] absolute left-3 top-3.5" />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="absolute right-3 top-3.5 text-[#747970] hover:text-[#20231F] dark:hover:text-[#FAFAF7] cursor-pointer"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <div>
              <label className="block text-[10px] font-sans font-semibold uppercase tracking-[0.14em] text-[#747970] dark:text-[#A3A098] mb-1">
                Confirm Password
              </label>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  required
                  minLength={8}
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Re-enter your password"
                  className="w-full bg-[#FAFAF7] dark:bg-[#171614] border border-[#DFE2DB] dark:border-[#302E29] rounded-[2px] pl-9 pr-4 py-2.5 min-h-[44px] text-sm text-[#20231F] dark:text-[#FAFAF7] focus:outline-none focus:border-[#52664A] focus:ring-1 focus:ring-[#52664A]"
                />
                <Lock className="w-4 h-4 text-[#747970] absolute left-3 top-3.5" />
              </div>
            </div>

            <Button
              type="submit"
              variant="primary"
              size="lg"
              isLoading={loading}
              className="w-full min-h-[44px]"
            >
              Create Password & Continue
            </Button>
          </form>
        </div>
      </div>

      <div className="text-center text-[11px] text-[#747970] dark:text-[#A3A098]">
        Protected by TailorBird Account Security
      </div>
    </div>
  );
};
