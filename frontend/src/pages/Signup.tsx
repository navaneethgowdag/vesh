import React, { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { User, AtSign, Mail, Lock, Eye, EyeOff, AlertCircle } from 'lucide-react';
import { Button } from '../components/ui/Button';
import { GoogleSignInButton } from '../components/auth/GoogleSignInButton';
import { TailorBirdLogo } from '../components/brand/TailorBirdLogo';
import { useApp } from '../context/AppContext';

export const Signup: React.FC = () => {
  const navigate = useNavigate();
  const { register, showToast, authError } = useApp();

  const [name, setName] = useState('');
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [gender, setGender] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [agreeTerms, setAgreeTerms] = useState(false);
  const [loading, setLoading] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const clearErrors = () => {
    if (formError) setFormError(null);
  };

  const isSubmittingRef = React.useRef(false);

  const handleSignup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (loading || isSubmittingRef.current) return;
    clearErrors();

    const cleanName = name.trim();
    const cleanUsername = username.trim().toLowerCase();
    const cleanEmail = email.trim().toLowerCase();

    if (!cleanName) {
      setFormError('Please enter your full name.');
      return;
    }

    if (cleanUsername.length < 3) {
      setFormError('Username must be at least 3 characters.');
      return;
    }

    if (!/^[a-zA-Z0-9_.-]+$/.test(cleanUsername)) {
      setFormError('Username can only contain letters, numbers, underscores, and dashes.');
      return;
    }

    if (!cleanEmail || !cleanEmail.includes('@') || !cleanEmail.includes('.')) {
      setFormError('Please enter a valid email address.');
      return;
    }

    if (!gender) {
      setFormError('Please select a gender option to personalize your wardrobe.');
      return;
    }

    if (password.length < 6) {
      setFormError('Password must be at least 6 characters.');
      return;
    }

    if (password !== confirmPassword) {
      setFormError('Passwords do not match.');
      return;
    }

    if (!agreeTerms) {
      setFormError('Please accept the Terms of Service to proceed.');
      return;
    }

    isSubmittingRef.current = true;
    setLoading(true);
    try {
      await register({
        name: cleanName,
        username: cleanUsername,
        email: cleanEmail,
        password,
        gender,
      });
      showToast('Welcome to TailorBird! Let us configure your wardrobe.', 'success');
      navigate('/onboarding');
    } catch (err: any) {
      const msg = err?.message || 'Failed to create account. Please try again.';
      setFormError(msg);
      showToast(msg, 'info');
    } finally {
      isSubmittingRef.current = false;
      setLoading(false);
    }
  };

  const displayedError = formError || authError;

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

        <p className="text-xs text-[#232923]/70 dark:text-[#F5F1E8]/75">TailorBird · Personal Wardrobe Studio</p>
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
              Organize your clothes and get outfits matched to your day.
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

          <div className="relative flex items-center justify-center">
            <div className="border-t border-[#DDD8CC] dark:border-[#343B36] w-full" />
            <span className="bg-[#FFFFFF] dark:bg-[#1F2421] px-3 text-[10px] font-sans uppercase tracking-[0.16em] font-semibold text-[#656A63] dark:text-[#A3ABA5] absolute">
              or register with email
            </span>
          </div>

          <form onSubmit={handleSignup} className="space-y-4">
            <div>
              <label className="block text-[10px] font-sans font-semibold uppercase tracking-[0.14em] text-[#656A63] dark:text-[#A3ABA5] mb-1">
                Full Name
              </label>
              <div className="relative">
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => {
                    setName(e.target.value);
                    clearErrors();
                  }}
                  className="w-full bg-[#F5F1E8] dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] rounded-[2px] pl-10 pr-4 py-2.5 min-h-[44px] text-sm text-[#232923] dark:text-[#F5F1E8] placeholder:text-[#656A63]/50 focus:outline-none focus:border-[#23483E] dark:focus:border-[#79A896]"
                  placeholder="e.g. Clara Vane"
                />
                <User className="w-4 h-4 text-[#656A63] absolute left-3.5 top-3.5" />
              </div>
            </div>

            <div>
              <label className="block text-[10px] font-sans font-semibold uppercase tracking-[0.14em] text-[#656A63] dark:text-[#A3ABA5] mb-1">
                Username
              </label>
              <div className="relative">
                <input
                  type="text"
                  required
                  value={username}
                  onChange={(e) => {
                    setUsername(e.target.value);
                    clearErrors();
                  }}
                  className="w-full bg-[#F5F1E8] dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] rounded-[2px] pl-10 pr-4 py-2.5 min-h-[44px] text-sm text-[#232923] dark:text-[#F5F1E8] placeholder:text-[#656A63]/50 focus:outline-none focus:border-[#23483E] dark:focus:border-[#79A896]"
                  placeholder="claravane"
                />
                <AtSign className="w-4 h-4 text-[#656A63] absolute left-3.5 top-3.5" />
              </div>
            </div>

            <div>
              <label className="block text-[10px] font-sans font-semibold uppercase tracking-[0.14em] text-[#656A63] dark:text-[#A3ABA5] mb-1">
                Email Address
              </label>
              <div className="relative">
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => {
                    setEmail(e.target.value);
                    clearErrors();
                  }}
                  className="w-full bg-[#F5F1E8] dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] rounded-[2px] pl-10 pr-4 py-2.5 min-h-[44px] text-sm text-[#232923] dark:text-[#F5F1E8] placeholder:text-[#656A63]/50 focus:outline-none focus:border-[#23483E] dark:focus:border-[#79A896]"
                  placeholder="you@domain.com"
                />
                <Mail className="w-4 h-4 text-[#656A63] absolute left-3.5 top-3.5" />
              </div>
            </div>

            <div>
              <label className="block text-[10px] font-sans font-semibold uppercase tracking-[0.14em] text-[#656A63] dark:text-[#A3ABA5] mb-1.5">
                Gender / Style Silhouette
              </label>
              <div className="grid grid-cols-2 gap-2">
                {[
                  { value: 'female', label: 'Female' },
                  { value: 'male', label: 'Male' },
                  { value: 'non-binary', label: 'Non-Binary' },
                  { value: 'prefer-not-to-say', label: 'Prefer not to say' },
                ].map((opt) => {
                  const active = gender === opt.value;
                  return (
                    <button
                      key={opt.value}
                      type="button"
                      onClick={() => {
                        setGender(opt.value);
                        clearErrors();
                      }}
                      className={`px-3 py-2.5 rounded-[2px] border text-xs font-sans font-medium transition-colors cursor-pointer text-center ${
                        active
                          ? 'bg-[#232923] dark:bg-[#F5F1E8] text-white dark:text-[#232923] border-[#232923] dark:border-[#F5F1E8] font-semibold'
                          : 'bg-[#F5F1E8] dark:bg-[#171A18] text-[#232923] dark:text-[#F5F1E8] border-[#DDD8CC] dark:border-[#343B36] hover:border-[#23483E] dark:hover:border-[#79A896]'
                      }`}
                    >
                      {opt.label}
                    </button>
                  );
                })}
              </div>
              <p className="mt-1 text-[11px] text-[#656A63] dark:text-[#A3ABA5] font-sans">
                Sets your default profile look and outfit categories.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-[10px] font-sans font-semibold uppercase tracking-[0.14em] text-[#656A63] dark:text-[#A3ABA5] mb-1">
                  Password
                </label>
                <div className="relative">
                  <input
                    type={showPassword ? 'text' : 'password'}
                    required
                    value={password}
                    onChange={(e) => {
                      setPassword(e.target.value);
                      clearErrors();
                    }}
                    className="w-full bg-[#F5F1E8] dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] rounded-[2px] pl-9 pr-8 py-2.5 min-h-[44px] text-sm text-[#232923] dark:text-[#F5F1E8] placeholder:text-[#656A63]/50 focus:outline-none focus:border-[#23483E] dark:focus:border-[#79A896]"
                    placeholder="Min 6 chars"
                  />
                  <Lock className="w-3.5 h-3.5 text-[#656A63] absolute left-3 top-3.5" />
                </div>
              </div>

              <div>
                <label className="block text-[10px] font-sans font-semibold uppercase tracking-[0.14em] text-[#656A63] dark:text-[#A3ABA5] mb-1">
                  Confirm
                </label>
                <div className="relative">
                  <input
                    type={showPassword ? 'text' : 'password'}
                    required
                    value={confirmPassword}
                    onChange={(e) => {
                      setConfirmPassword(e.target.value);
                      clearErrors();
                    }}
                    className="w-full bg-[#F5F1E8] dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] rounded-[2px] pl-9 pr-8 py-2.5 min-h-[44px] text-sm text-[#232923] dark:text-[#F5F1E8] placeholder:text-[#656A63]/50 focus:outline-none focus:border-[#23483E] dark:focus:border-[#79A896]"
                    placeholder="Repeat"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    className="absolute right-2.5 top-3 p-1 text-[#656A63] hover:text-[#232923] dark:hover:text-[#F5F1E8] cursor-pointer"
                  >
                    {showPassword ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                  </button>
                </div>
              </div>
            </div>

            <div className="pt-2">
              <label className="flex items-start gap-2.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={agreeTerms}
                  onChange={(e) => {
                    setAgreeTerms(e.target.checked);
                    clearErrors();
                  }}
                  className="w-4 h-4 mt-0.5 rounded-[2px] text-[#23483E] focus:ring-[#23483E] border-[#DDD8CC] dark:border-[#343B36]"
                />
                <span className="text-xs text-[#656A63] dark:text-[#A3ABA5] leading-relaxed font-sans">
                  I agree to the Terms of Service, Privacy Policy, and Community Standards.
                </span>
              </label>
            </div>

            <Button
              type="submit"
              variant="primary"
              size="md"
              isLoading={loading}
              loadingText="Creating Account..."
              className="w-full mt-3 min-h-[44px] shadow-xs cursor-pointer font-sans uppercase tracking-[0.14em] text-xs"
            >
              Complete Registration
            </Button>
          </form>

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
