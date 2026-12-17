import React, { useState, useEffect } from 'react';
import { useNavigate, useLocation, useSearchParams, Link } from 'react-router-dom';
import { Lock, Mail, Eye, EyeOff, AlertCircle, Info } from 'lucide-react';
import { Button } from '../components/ui/Button';
import { GoogleSignInButton } from '../components/auth/GoogleSignInButton';
import { TailorBirdLogo } from '../components/brand/TailorBirdLogo';
import { useApp } from '../context/AppContext';

export const Login: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const { login, showToast, authError } = useApp();

  const [usernameOrEmail, setUsernameOrEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [googleError, setGoogleError] = useState<string | null>(null);

  const destination = (location.state as any)?.from?.pathname || '/daily-fit';
  const oauthError = searchParams.get('error');
  const oauthEmail = searchParams.get('email');

  useEffect(() => {
    const customMsg = searchParams.get('message');
    if (oauthError === 'account_collision') {
      if (oauthEmail) {
        setUsernameOrEmail(oauthEmail);
      }
    } else if (oauthError === 'cancelled') {
      showToast('Google sign-in was cancelled.', 'info');
    } else if (oauthError === 'invalid_state') {
      setGoogleError('Security validation failed (invalid state token). Please try again.');
    } else if (oauthError === 'invalid_ticket') {
      setGoogleError('Authentication exchange timed out. Please try signing in again.');
    } else if (oauthError === 'database_unavailable') {
      setGoogleError(customMsg || 'Service is temporarily unavailable. Please try again in a moment.');
    } else if (oauthError) {
      setGoogleError(customMsg || 'Google sign-in could not be completed. Please use your password or try again.');
    }
  }, [oauthError, oauthEmail, searchParams]);

  const isSubmittingRef = React.useRef(false);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (loading || isSubmittingRef.current) return;
    if (!usernameOrEmail.trim() || !password) return;

    isSubmittingRef.current = true;
    setLoading(true);
    try {
      await login(usernameOrEmail.trim(), password);
      showToast('Welcome back to TailorBird', 'success');
      navigate(destination, { replace: true });
    } catch (err: any) {
      showToast(err?.message || 'Invalid credentials', 'info');
    } finally {
      isSubmittingRef.current = false;
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F5F1E8] dark:bg-[#171A18] grid grid-cols-1 lg:grid-cols-12 transition-colors duration-200">
      {/* Desktop Left Editorial Wardrobe Panel */}
      <div className="hidden lg:flex lg:col-span-6 bg-[#23483E] text-[#F5F1E8] p-12 xl:p-16 flex-col justify-between relative overflow-hidden">
        <TailorBirdLogo size="md" onClick={() => navigate('/')} />

        <div className="space-y-8 max-w-lg my-auto">
          <h1 className="font-condensed text-6xl xl:text-7xl font-bold leading-[0.95] tracking-tight">
            Welcome back to your wardrobe.
          </h1>
          <div className="grid grid-cols-3 gap-3">
            {[
              { label: 'Shirt', bg: '#EBD386', img: 'https://images.unsplash.com/photo-1596755094514-f87e34085b2c?auto=format&fit=crop&w=500&q=80' },
              { label: 'Pants', bg: '#A3B8CE', img: 'https://images.unsplash.com/photo-1624378439575-d8705ad7ae80?auto=format&fit=crop&w=500&q=80' },
              { label: 'Shoes', bg: '#E3B29D', img: 'https://images.unsplash.com/photo-1549298916-b41d501d3772?auto=format&fit=crop&w=500&q=80' },
            ].map((piece) => (
              <div key={piece.label} className="space-y-1.5">
                <div className="aspect-[3/4] rounded-[4px] overflow-hidden" style={{ backgroundColor: piece.bg }}>
                  <img src={piece.img} alt={piece.label} className="w-full h-full object-cover" loading="eager" />
                </div>
                <p className="text-xs font-medium text-[#F5F1E8]/85 text-center">{piece.label}</p>
              </div>
            ))}
          </div>
        </div>

        <p className="text-xs text-[#DCE7E2]/80">TailorBird · Personal Wardrobe Studio</p>
      </div>

      {/* Right Column: Immediate Sign-In Form */}
      <div className="lg:col-span-6 flex flex-col justify-between py-8 px-4 sm:px-8 lg:px-14">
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

        <div className="sm:mx-auto sm:w-full sm:max-w-md my-auto py-6">
          <div className="mb-7">
            <h2 className="lg:hidden font-condensed text-4xl font-bold text-[#232923] dark:text-[#F5F1E8] tracking-tight leading-none mb-2">
              Welcome back to your wardrobe.
            </h2>
            <h2 className="hidden lg:block text-2xl font-sans font-semibold text-[#232923] dark:text-[#F5F1E8] tracking-tight">
              Sign in
            </h2>
            <p className="mt-1.5 text-sm text-[#656A63] dark:text-[#A3ABA5] font-sans">
              Access your organized closet and daily outfits.
            </p>
          </div>

          <div className="bg-[#FFFFFF] dark:bg-[#1F2421] py-7 px-6 sm:px-8 rounded-[4px] border border-[#DDD8CC] dark:border-[#343B36] space-y-5">
          {oauthError === 'account_collision' && (
            <div className="p-3.5 rounded-[2px] bg-[#F5F1E8] dark:bg-[#171A18] border border-amber-500/40 flex items-start gap-2.5 text-xs text-amber-900 dark:text-amber-200">
              <Info className="w-4 h-4 flex-shrink-0 mt-0.5 text-[#23483E]" />
              <div>
                <span className="font-semibold block mb-0.5">Account already exists</span>
                An account with {oauthEmail ? <strong className="font-semibold">{oauthEmail}</strong> : 'this email'} was created using a password. Please sign in below with your password to access your account.
              </div>
            </div>
          )}

          {(authError || googleError) && (
            <div className="p-3.5 rounded-[2px] bg-[#B44D4D]/10 border border-[#B44D4D]/30 flex items-start gap-2.5 text-xs text-[#B44D4D] dark:text-rose-300">
              <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
              <span>{authError || googleError}</span>
            </div>
          )}

          {/* Social Sign In */}
          <GoogleSignInButton
            destination={destination}
            action="login"
            onError={(msg) => setGoogleError(msg)}
          />

          <div className="relative flex items-center justify-center">
            <div className="border-t border-[#DDD8CC] dark:border-[#343B36] w-full" />
            <span className="bg-[#FFFFFF] dark:bg-[#1F2421] px-3 text-[10px] font-sans uppercase tracking-[0.16em] font-semibold text-[#656A63] dark:text-[#A3ABA5] absolute">
              or continue with email
            </span>
          </div>

          <form onSubmit={handleLogin} className="space-y-4">
            <div>
              <label
                htmlFor="username_or_email"
                className="block text-[10px] font-sans font-semibold uppercase tracking-[0.14em] text-[#656A63] dark:text-[#A3ABA5] mb-1.5"
              >
                Username or Email
              </label>
              <div className="relative">
                <input
                  id="username_or_email"
                  type="text"
                  required
                  autoComplete="username"
                  value={usernameOrEmail}
                  onChange={(e) => setUsernameOrEmail(e.target.value)}
                  className="w-full bg-[#F5F1E8] dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] rounded-[2px] pl-10 pr-4 py-2.5 min-h-[44px] text-sm text-[#232923] dark:text-[#F5F1E8] placeholder:text-[#656A63]/50 focus:outline-none focus:border-[#23483E] dark:focus:border-[#79A896]"
                  placeholder="your_username or you@domain.com"
                />
                <Mail className="w-4 h-4 text-[#656A63] absolute left-3.5 top-3.5" />
              </div>
            </div>

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label
                  htmlFor="password"
                  className="block text-[10px] font-sans font-semibold uppercase tracking-[0.14em] text-[#656A63] dark:text-[#A3ABA5]"
                >
                  Password
                </label>
                <button
                  type="button"
                  onClick={() => showToast('Password recovery link sent if email matches', 'info')}
                  className="text-xs text-[#656A63] dark:text-[#A3ABA5] hover:text-[#23483E] dark:hover:text-[#79A896] font-sans cursor-pointer transition-colors"
                >
                  Forgot password?
                </button>
              </div>
              <div className="relative">
                <input
                  id="password"
                  type={showPassword ? 'text' : 'password'}
                  required
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full bg-[#F5F1E8] dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] rounded-[2px] pl-10 pr-10 py-2.5 min-h-[44px] text-sm text-[#232923] dark:text-[#F5F1E8] placeholder:text-[#656A63]/50 focus:outline-none focus:border-[#23483E] dark:focus:border-[#79A896]"
                  placeholder="••••••••"
                />
                <Lock className="w-4 h-4 text-[#656A63] absolute left-3.5 top-3.5" />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="absolute right-3 top-3 p-1 text-[#656A63] hover:text-[#232923] dark:hover:text-[#F5F1E8] cursor-pointer"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <Button
              type="submit"
              variant="primary"
              size="md"
              isLoading={loading}
              loadingText="Signing In..."
              className="w-full mt-3 min-h-[44px] shadow-xs cursor-pointer font-sans uppercase tracking-[0.14em] text-xs"
            >
              Sign In to Wardrobe
            </Button>
          </form>

          <div className="pt-4 border-t border-[#DDD8CC] dark:border-[#343B36] text-center">
            <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] font-sans">
              New to TailorBird?{' '}
              <Link
                to="/signup"
                className="text-[#23483E] dark:text-[#79A896] hover:underline font-semibold ml-1"
              >
                Create your account &rarr;
              </Link>
            </p>
          </div>
        </div>
      </div>

      <div className="max-w-md w-full mx-auto text-center lg:text-left text-xs font-sans text-[#656A63] dark:text-[#A3ABA5]">
        TailorBird · Personal Wardrobe Planner
      </div>
      </div>
    </div>
  );
};
