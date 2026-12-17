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
    <div className="min-h-screen bg-[#F7F6F2] dark:bg-[#171614] flex flex-col justify-between py-10 px-4 sm:px-6 lg:px-8 transition-colors duration-200">
      {/* Top Bar with brand */}
      <div className="max-w-md w-full mx-auto flex items-center justify-between">
        <TailorBirdLogo size="md" onClick={() => navigate('/')} />
        <Link
          to="/"
          className="text-xs font-sans font-semibold uppercase tracking-[0.12em] text-[#73736D] dark:text-[#A3A098] hover:text-[#222321] dark:hover:text-[#F7F6F2]"
        >
          Home
        </Link>
      </div>

      {/* Main Registration Container */}
      <div className="sm:mx-auto sm:w-full sm:max-w-md my-auto py-6">
        <div className="text-center mb-6">
          <h1 className="text-4xl font-serif font-medium text-[#222321] dark:text-[#F2EFE9] tracking-tight leading-tight">
            <span>Create your </span>
            <span className="italic font-normal text-[#713D46] dark:text-[#B3747D]">wardrobe</span>
          </h1>
          <p className="mt-2 text-xs sm:text-sm text-[#73736D] dark:text-[#A3A098] font-sans">
            Organize your clothes and get outfits matched to your day.
          </p>
        </div>

        <div className="bg-[#FFFFFF] dark:bg-[#201E1B] py-8 px-6 sm:px-9 rounded-[4px] border border-[#DEDDD7] dark:border-[#302E29] shadow-sm space-y-5">
          {displayedError && (
            <div className="p-3.5 rounded-[2px] bg-[#9E3B40]/10 border border-[#9E3B40]/30 flex items-start gap-2.5 text-xs text-[#9E3B40] dark:text-rose-300">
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
            <div className="border-t border-[#DEDDD7] dark:border-[#302E29] w-full" />
            <span className="bg-[#FFFFFF] dark:bg-[#201E1B] px-3 text-[10px] font-sans uppercase tracking-[0.16em] font-semibold text-[#73736D] dark:text-[#A3A098] absolute">
              or register with email
            </span>
          </div>

          <form onSubmit={handleSignup} className="space-y-4">
            <div>
              <label className="block text-[10px] font-sans font-semibold uppercase tracking-[0.14em] text-[#73736D] dark:text-[#A3A098] mb-1">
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
                  className="w-full bg-[#F7F6F2] dark:bg-[#171614] border border-[#DEDDD7] dark:border-[#302E29] rounded-[2px] pl-10 pr-4 py-2.5 min-h-[44px] text-sm text-[#222321] dark:text-[#F7F6F2] placeholder:text-[#73736D]/50 focus:outline-none focus:border-[#713D46] dark:focus:border-[#B3747D]"
                  placeholder="e.g. Clara Vane"
                />
                <User className="w-4 h-4 text-[#73736D] absolute left-3.5 top-3.5" />
              </div>
            </div>

            <div>
              <label className="block text-[10px] font-sans font-semibold uppercase tracking-[0.14em] text-[#73736D] dark:text-[#A3A098] mb-1">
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
                  className="w-full bg-[#F7F6F2] dark:bg-[#171614] border border-[#DEDDD7] dark:border-[#302E29] rounded-[2px] pl-10 pr-4 py-2.5 min-h-[44px] text-sm text-[#222321] dark:text-[#F7F6F2] placeholder:text-[#73736D]/50 focus:outline-none focus:border-[#713D46] dark:focus:border-[#B3747D]"
                  placeholder="claravane"
                />
                <AtSign className="w-4 h-4 text-[#73736D] absolute left-3.5 top-3.5" />
              </div>
            </div>

            <div>
              <label className="block text-[10px] font-sans font-semibold uppercase tracking-[0.14em] text-[#73736D] dark:text-[#A3A098] mb-1">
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
                  className="w-full bg-[#F7F6F2] dark:bg-[#171614] border border-[#DEDDD7] dark:border-[#302E29] rounded-[2px] pl-10 pr-4 py-2.5 min-h-[44px] text-sm text-[#222321] dark:text-[#F7F6F2] placeholder:text-[#73736D]/50 focus:outline-none focus:border-[#713D46] dark:focus:border-[#B3747D]"
                  placeholder="you@domain.com"
                />
                <Mail className="w-4 h-4 text-[#73736D] absolute left-3.5 top-3.5" />
              </div>
            </div>

            <div>
              <label className="block text-[10px] font-sans font-semibold uppercase tracking-[0.14em] text-[#73736D] dark:text-[#A3A098] mb-1.5">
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
                          ? 'bg-[#222321] dark:bg-[#F7F6F2] text-white dark:text-[#222321] border-[#222321] dark:border-[#F7F6F2] font-semibold'
                          : 'bg-[#F7F6F2] dark:bg-[#171614] text-[#222321] dark:text-[#F7F6F2] border-[#DEDDD7] dark:border-[#302E29] hover:border-[#713D46] dark:hover:border-[#B3747D]'
                      }`}
                    >
                      {opt.label}
                    </button>
                  );
                })}
              </div>
              <p className="mt-1 text-[11px] text-[#73736D] dark:text-[#A3A098] font-sans">
                Sets your default profile look and outfit categories.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-[10px] font-sans font-semibold uppercase tracking-[0.14em] text-[#73736D] dark:text-[#A3A098] mb-1">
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
                    className="w-full bg-[#F7F6F2] dark:bg-[#171614] border border-[#DEDDD7] dark:border-[#302E29] rounded-[2px] pl-9 pr-8 py-2.5 min-h-[44px] text-sm text-[#222321] dark:text-[#F7F6F2] placeholder:text-[#73736D]/50 focus:outline-none focus:border-[#713D46] dark:focus:border-[#B3747D]"
                    placeholder="Min 6 chars"
                  />
                  <Lock className="w-3.5 h-3.5 text-[#73736D] absolute left-3 top-3.5" />
                </div>
              </div>

              <div>
                <label className="block text-[10px] font-sans font-semibold uppercase tracking-[0.14em] text-[#73736D] dark:text-[#A3A098] mb-1">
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
                    className="w-full bg-[#F7F6F2] dark:bg-[#171614] border border-[#DEDDD7] dark:border-[#302E29] rounded-[2px] pl-9 pr-8 py-2.5 min-h-[44px] text-sm text-[#222321] dark:text-[#F7F6F2] placeholder:text-[#73736D]/50 focus:outline-none focus:border-[#713D46] dark:focus:border-[#B3747D]"
                    placeholder="Repeat"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    className="absolute right-2.5 top-3 p-1 text-[#73736D] hover:text-[#222321] dark:hover:text-[#F7F6F2] cursor-pointer"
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
                  className="w-4 h-4 mt-0.5 rounded-[2px] text-[#713D46] focus:ring-[#713D46] border-[#DEDDD7] dark:border-[#302E29]"
                />
                <span className="text-xs text-[#73736D] dark:text-[#A3A098] leading-relaxed font-sans">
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

          <div className="pt-3 border-t border-[#DEDDD7] dark:border-[#302E29] text-center">
            <p className="text-xs text-[#73736D] dark:text-[#A3A098] font-sans">
              Already have an account?{' '}
              <Link
                to="/login"
                className="text-[#713D46] dark:text-[#B3747D] hover:underline font-semibold ml-1"
              >
                Sign In &rarr;
              </Link>
            </p>
          </div>
        </div>
      </div>

      {/* Footer minimal info */}
      <div className="text-center text-[11px] font-sans font-medium text-[#73736D] dark:text-[#A3A098]">
        TailorBird · Personal Wardrobe Planner
      </div>
    </div>
  );
};

export default Signup;
