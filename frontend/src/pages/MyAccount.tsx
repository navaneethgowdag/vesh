import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  User,
  Sliders,
  Shirt,
  Sun,
  Moon,
  Laptop,
  Shield,
  Save,
  RotateCcw,
  Eye,
  EyeOff,
  Lock,
  Brain,
  LogOut,
  MapPin,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { EditorialPageHeader } from '../components/editorial/EditorialPageHeader';
import { Button } from '../components/ui/Button';
import { Avatar } from '../components/ui/Avatar';
import { PullToRefresh } from '../components/ui/PullToRefresh';
import { ProfilePhotoUploader } from '../components/profile/ProfilePhotoUploader';
import { StylingProfileManager } from '../components/profile/StylingProfileManager';
import { useApp, useCurrentUser } from '../context/AppContext';
import { useTheme } from '../context/ThemeContext';
import { UserSettings, LearnedPreferences, LaundrySettings } from '../types';
import { api } from '../services/api';
import { cn } from '../utils/cn';

type AccountSection = 'profile' | 'styling' | 'laundry' | 'appearance' | 'security';

export const MyAccount: React.FC = () => {
  const { userSettings, updateUserSettings, wardrobe, logout, showToast, refreshData } = useApp();
  const currentUser = useCurrentUser();
  const { themePreference, setThemePreference } = useTheme();
  const navigate = useNavigate();

  const [section, setSection] = useState<AccountSection>('profile');
  const [formData, setFormData] = useState<UserSettings>(userSettings);
  const [isSaving, setIsSaving] = useState(false);

  // Laundry state
  const [laundryData, setLaundryData] = useState<LaundrySettings>({
    default_max_wears: 2,
    default_wash_days: 4,
    category_overrides: {},
    same_item_cooldown_days: 1,
    auto_return_from_laundry: true,
  });
  const [isLoadingLaundry, setIsLoadingLaundry] = useState(false);

  // Learned preferences state
  const [learnedData, setLearnedData] = useState<LearnedPreferences | null>(null);
  const [isLoadingLearned, setIsLoadingLearned] = useState(false);
  const [isResettingLearned, setIsResettingLearned] = useState(false);

  // Password state
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmNewPassword, setConfirmNewPassword] = useState('');
  const [showPasswordFields, setShowPasswordFields] = useState(false);
  const [isUpdatingPassword, setIsUpdatingPassword] = useState(false);
  const [passwordError, setPasswordError] = useState<string | null>(null);

  useEffect(() => {
    setFormData(userSettings);
  }, [userSettings]);

  useEffect(() => {
    if (section === 'laundry') {
      setIsLoadingLaundry(true);
      api.laundry
        .getSettings()
        .then(setLaundryData)
        .catch(() => {})
        .finally(() => setIsLoadingLaundry(false));
    } else if (section === 'appearance') {
      setIsLoadingLearned(true);
      api.personalization
        .getLearned()
        .then(setLearnedData)
        .catch(() => {})
        .finally(() => setIsLoadingLearned(false));
    }
  }, [section]);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSaving(true);
    try {
      await updateUserSettings(formData);
      showToast('Account details saved.', 'success');
    } catch (err: any) {
      showToast(err?.message || 'Failed to save account details.', 'info');
    } finally {
      setIsSaving(false);
    }
  };

  const handleSaveLaundry = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSaving(true);
    try {
      const saved = await api.laundry.updateSettings(laundryData);
      setLaundryData(saved);
      showToast('Laundry and wear rules saved.', 'success');
    } catch (err: any) {
      showToast(err?.message || 'Failed to save laundry settings.', 'info');
    } finally {
      setIsSaving(false);
    }
  };

  const handleResetLaundryDefaults = async () => {
    try {
      const defaults: LaundrySettings = {
        default_max_wears: 2,
        default_wash_days: 4,
        category_overrides: {},
        same_item_cooldown_days: 1,
        auto_return_from_laundry: true,
      };
      const saved = await api.laundry.updateSettings(defaults);
      setLaundryData(saved);
      showToast('Laundry rules reset to defaults.', 'info');
    } catch {
      showToast('Could not reset laundry defaults.', 'info');
    }
  };

  const handleResetLearned = async () => {
    setIsResettingLearned(true);
    try {
      await api.personalization.reset();
      const fresh = await api.personalization.getLearned();
      setLearnedData(fresh);
      showToast('Learned style preferences cleared.', 'info');
    } catch {
      showToast('Could not reset learned preferences.', 'info');
    } finally {
      setIsResettingLearned(false);
    }
  };

  const handleUpdatePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setPasswordError(null);
    const requiresCurrent = Boolean(currentUser.has_password ?? true);

    if (requiresCurrent && !currentPassword) {
      setPasswordError('Please enter your current password.');
      return;
    }
    if (newPassword.length < 8) {
      setPasswordError('New password must be at least 8 characters.');
      return;
    }
    if (newPassword !== confirmNewPassword) {
      setPasswordError('Passwords do not match.');
      return;
    }

    setIsUpdatingPassword(true);
    try {
      const res = await api.auth.updatePassword({
        current_password: requiresCurrent ? currentPassword : undefined,
        new_password: newPassword,
      });
      setCurrentPassword('');
      setNewPassword('');
      setConfirmNewPassword('');
      await refreshData(true);
      showToast(res.message || 'Password updated.', 'success');
    } catch (err: any) {
      setPasswordError(err?.message || 'Could not update password.');
    } finally {
      setIsUpdatingPassword(false);
    }
  };

  const handleLogout = async () => {
    try {
      await logout();
    } finally {
      navigate('/login');
    }
  };

  const sections: Array<{ id: AccountSection; label: string; icon: React.ComponentType<{ className?: string }> }> = [
    { id: 'profile', label: 'Personal Profile', icon: User },
    { id: 'styling', label: 'Styling & Lifestyle', icon: Sliders },
    { id: 'laundry', label: 'Laundry & Wear Rules', icon: Shirt },
    { id: 'appearance', label: 'Appearance & AI', icon: Sun },
    { id: 'security', label: 'Security & Password', icon: Shield },
  ];

  const rawConfidence = learnedData?.confidence ?? learnedData?.confidenceScore ?? 0;
  const confidencePercent = Math.round(
    Math.min(1, Math.max(0, typeof rawConfidence === 'number' ? rawConfidence : 0)) * 100
  );

  return (
    <AppShell>
      <PullToRefresh onRefresh={() => refreshData(true)}>
        <div className="space-y-8 pb-20">
          <EditorialPageHeader
            title="My"
            italicTitle="Account"
            description="Manage your profile, styling preferences, laundry rules, and security."
          />

          {/* Clean Profile Summary Header */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-6 border-b border-[#DDD8CC] dark:border-[#343B36]">
            <div className="flex items-center gap-4">
              <Avatar
                src={currentUser.avatar}
                alt={currentUser.name}
                size="xl"
                isVerified={currentUser.isVerified}
              />
              <div>
                <h2 className="text-xl font-display font-semibold text-[#232923] dark:text-[#F5F1E8]">
                  {currentUser.name}
                </h2>
                <p className="text-sm text-[#656A63] dark:text-[#A3ABA5]">{currentUser.email}</p>
                <div className="flex flex-wrap items-center gap-3 mt-1.5 text-xs text-[#656A63] dark:text-[#A3ABA5]">
                  {currentUser.location && (
                    <span className="inline-flex items-center gap-1">
                      <MapPin className="w-3.5 h-3.5" />
                      {currentUser.location}
                    </span>
                  )}
                  <span>{wardrobe.length} wardrobe pieces</span>
                </div>
              </div>
            </div>

            <Button
              variant="outline"
              size="sm"
              onClick={handleLogout}
              icon={<LogOut className="w-4 h-4" />}
            >
              Sign Out
            </Button>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Section Selector */}
            <nav
              aria-label="Account sections"
              className="lg:col-span-4 flex lg:flex-col gap-1.5 overflow-x-auto pb-1 lg:pb-0 hide-scrollbar"
            >
              {sections.map((item) => {
                const Icon = item.icon;
                const active = section === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setSection(item.id)}
                    className={cn(
                      'flex items-center gap-3 px-3.5 py-2.5 min-h-[44px] rounded-[3px] text-sm font-medium whitespace-nowrap transition-colors cursor-pointer text-left',
                      active
                        ? 'bg-[#DCE7E2] dark:bg-[#1D3830] text-[#232923] dark:text-[#F5F1E8] font-semibold'
                        : 'text-[#656A63] dark:text-[#A3ABA5] hover:text-[#232923] dark:hover:text-[#F5F1E8] hover:bg-[#EDE7DA] dark:hover:bg-[#262C28]'
                    )}
                  >
                    <Icon
                      className={cn(
                        'w-4 h-4 shrink-0',
                        active ? 'text-[#23483E] dark:text-[#79A896]' : 'text-[#656A63] dark:text-[#A3ABA5]'
                      )}
                    />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </nav>

            {/* Section Content */}
            <div className="lg:col-span-8 bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] rounded-[4px] p-5 sm:p-6">
              {section === 'profile' && (
                <form onSubmit={handleSaveProfile} className="space-y-6">
                  <div>
                    <h3 className="text-lg font-display font-semibold text-[#232923] dark:text-[#F5F1E8]">
                      Personal Profile
                    </h3>
                    <p className="text-sm text-[#656A63] dark:text-[#A3ABA5] mt-0.5">
                      Update your photo, display name, and default city for weather-matched outfits.
                    </p>
                  </div>

                  <ProfilePhotoUploader />

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div>
                      <label className="block text-xs font-medium text-[#232923] dark:text-[#F5F1E8] mb-1.5">
                        Display Name
                      </label>
                      <input
                        type="text"
                        value={formData.account.name}
                        onChange={(e) =>
                          setFormData({
                            ...formData,
                            account: { ...formData.account, name: e.target.value },
                          })
                        }
                        className="w-full px-3.5 py-2.5 min-h-[44px] rounded-[3px] bg-[#F5F1E8] dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] text-sm text-[#232923] dark:text-[#F5F1E8] focus:outline-none focus:border-[#23483E]"
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-medium text-[#232923] dark:text-[#F5F1E8] mb-1.5">
                        City / Location
                      </label>
                      <input
                        type="text"
                        value={formData.account.location}
                        onChange={(e) =>
                          setFormData({
                            ...formData,
                            account: { ...formData.account, location: e.target.value },
                          })
                        }
                        placeholder="e.g. Bengaluru, London, New York"
                        className="w-full px-3.5 py-2.5 min-h-[44px] rounded-[3px] bg-[#F5F1E8] dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] text-sm text-[#232923] dark:text-[#F5F1E8] focus:outline-none focus:border-[#23483E]"
                      />
                    </div>
                  </div>

                  <div className="flex justify-end pt-2">
                    <Button
                      type="submit"
                      variant="primary"
                      isLoading={isSaving}
                      icon={<Save className="w-4 h-4" />}
                    >
                      Save Profile
                    </Button>
                  </div>
                </form>
              )}

              {section === 'styling' && (
                <div className="space-y-4">
                  <div>
                    <h3 className="text-lg font-display font-semibold text-[#232923] dark:text-[#F5F1E8]">
                      Styling Preferences &amp; Routine
                    </h3>
                    <p className="text-sm text-[#656A63] dark:text-[#A3ABA5] mt-0.5">
                      Your authoritative style, color, fit, and weekly routine preferences used for Daily Fit and Weekly Planner.
                    </p>
                  </div>
                  <StylingProfileManager />
                </div>
              )}

              {section === 'laundry' && (
                <form onSubmit={handleSaveLaundry} className="space-y-6">
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div>
                      <h3 className="text-lg font-display font-semibold text-[#232923] dark:text-[#F5F1E8]">
                        Laundry &amp; Wear Rules
                      </h3>
                      <p className="text-sm text-[#656A63] dark:text-[#A3ABA5] mt-0.5">
                        Control how many times garments are worn before washing and how long they stay unavailable.
                      </p>
                    </div>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={handleResetLaundryDefaults}
                      icon={<RotateCcw className="w-3.5 h-3.5" />}
                    >
                      Reset Defaults
                    </Button>
                  </div>

                  {isLoadingLaundry ? (
                    <p className="text-sm text-[#656A63]">Loading laundry rules...</p>
                  ) : (
                    <div className="space-y-5">
                      <div>
                        <div className="flex justify-between text-sm mb-1.5">
                          <span className="font-medium text-[#232923] dark:text-[#F5F1E8]">
                            Default Wear Limit
                          </span>
                          <span className="text-[#23483E] dark:text-[#79A896] font-semibold">
                            {laundryData.default_max_wears} {laundryData.default_max_wears === 1 ? 'wear' : 'wears'}
                          </span>
                        </div>
                        <input
                          type="range"
                          min={1}
                          max={30}
                          value={laundryData.default_max_wears}
                          onChange={(e) =>
                            setLaundryData({ ...laundryData, default_max_wears: parseInt(e.target.value, 10) || 1 })
                          }
                          className="w-full accent-[#23483E]"
                        />
                      </div>

                      <div>
                        <div className="flex justify-between text-sm mb-1.5">
                          <span className="font-medium text-[#232923] dark:text-[#F5F1E8]">
                            Laundry Turnaround Days
                          </span>
                          <span className="text-[#23483E] dark:text-[#79A896] font-semibold">
                            {laundryData.default_wash_days} {laundryData.default_wash_days === 1 ? 'day' : 'days'}
                          </span>
                        </div>
                        <input
                          type="range"
                          min={0}
                          max={14}
                          value={laundryData.default_wash_days}
                          onChange={(e) =>
                            setLaundryData({ ...laundryData, default_wash_days: parseInt(e.target.value, 10) || 0 })
                          }
                          className="w-full accent-[#23483E]"
                        />
                      </div>

                      <div>
                        <div className="flex justify-between text-sm mb-1.5">
                          <span className="font-medium text-[#232923] dark:text-[#F5F1E8]">
                            Same-Item Rest Cooldown
                          </span>
                          <span className="text-[#23483E] dark:text-[#79A896] font-semibold">
                            {laundryData.same_item_cooldown_days} {laundryData.same_item_cooldown_days === 1 ? 'day' : 'days'}
                          </span>
                        </div>
                        <input
                          type="range"
                          min={0}
                          max={7}
                          value={laundryData.same_item_cooldown_days}
                          onChange={(e) =>
                            setLaundryData({ ...laundryData, same_item_cooldown_days: parseInt(e.target.value, 10) || 0 })
                          }
                          className="w-full accent-[#23483E]"
                        />
                      </div>

                      <label className="flex items-center gap-3 cursor-pointer text-sm text-[#232923] dark:text-[#F5F1E8]">
                        <input
                          type="checkbox"
                          checked={laundryData.auto_return_from_laundry}
                          onChange={(e) =>
                            setLaundryData({ ...laundryData, auto_return_from_laundry: e.target.checked })
                          }
                          className="w-4 h-4 accent-[#23483E]"
                        />
                        <span>Automatically return garments to clean status after turnaround days</span>
                      </label>
                    </div>
                  )}

                  <div className="flex justify-end pt-2">
                    <Button type="submit" variant="primary" isLoading={isSaving} icon={<Save className="w-4 h-4" />}>
                      Save Laundry Rules
                    </Button>
                  </div>
                </form>
              )}

              {section === 'appearance' && (
                <div className="space-y-8">
                  <div className="space-y-4">
                    <div>
                      <h3 className="text-lg font-display font-semibold text-[#232923] dark:text-[#F5F1E8]">
                        Theme Preference
                      </h3>
                      <p className="text-sm text-[#656A63] dark:text-[#A3ABA5] mt-0.5">
                        Choose light, warm charcoal dark, or match your device setting.
                      </p>
                    </div>

                    <div className="grid grid-cols-3 gap-3">
                      {[
                        { id: 'light' as const, label: 'Light', icon: Sun },
                        { id: 'dark' as const, label: 'Dark', icon: Moon },
                        { id: 'system' as const, label: 'System', icon: Laptop },
                      ].map((opt) => {
                        const Icon = opt.icon;
                        const active = themePreference === opt.id;
                        return (
                          <button
                            key={opt.id}
                            type="button"
                            onClick={() => setThemePreference(opt.id)}
                            className={cn(
                              'flex flex-col items-center justify-center gap-2 p-4 min-h-[76px] rounded-[4px] border text-sm font-medium transition-colors cursor-pointer',
                              active
                                ? 'bg-[#DCE7E2] dark:bg-[#1D3830] border-[#23483E] text-[#232923] dark:text-[#F5F1E8]'
                                : 'bg-[#F5F1E8] dark:bg-[#171A18] border-[#DDD8CC] dark:border-[#343B36] text-[#656A63] dark:text-[#A3ABA5] hover:border-[#23483E]'
                            )}
                          >
                            <Icon className="w-4 h-4" />
                            <span>{opt.label}</span>
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  <div className="pt-6 border-t border-[#DDD8CC] dark:border-[#343B36] space-y-4">
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                      <div>
                        <h3 className="text-lg font-display font-semibold text-[#232923] dark:text-[#F5F1E8]">
                          Recommendation Personalization
                        </h3>
                        <p className="text-sm text-[#656A63] dark:text-[#A3ABA5] mt-0.5">
                          {isLoadingLearned
                            ? 'Loading personalization signals...'
                            : `Personalization confidence: ${confidencePercent}%`}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={() => navigate('/model-learning')}
                          icon={<Brain className="w-4 h-4" />}
                        >
                          Model Learning
                        </Button>
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          isLoading={isResettingLearned}
                          onClick={handleResetLearned}
                          icon={<RotateCcw className="w-3.5 h-3.5" />}
                        >
                          Reset Signals
                        </Button>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {section === 'security' && (
                <form onSubmit={handleUpdatePassword} className="space-y-5">
                  <div className="flex items-center justify-between">
                    <div>
                      <h3 className="text-lg font-display font-semibold text-[#232923] dark:text-[#F5F1E8]">
                        Password &amp; Security
                      </h3>
                      <p className="text-sm text-[#656A63] dark:text-[#A3ABA5] mt-0.5">
                        {currentUser.has_password === false
                          ? 'Create a password for your account.'
                          : 'Update your account password.'}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => setShowPasswordFields(!showPasswordFields)}
                      className="inline-flex items-center gap-1.5 text-xs font-medium text-[#656A63] hover:text-[#232923] dark:hover:text-[#F5F1E8] cursor-pointer"
                    >
                      {showPasswordFields ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                      <span>{showPasswordFields ? 'Hide' : 'Show'}</span>
                    </button>
                  </div>

                  {passwordError && (
                    <div className="p-3 rounded-[3px] bg-[#B44D4D]/10 border border-[#B44D4D]/30 text-sm text-[#B44D4D]">
                      {passwordError}
                    </div>
                  )}

                  {(currentUser.has_password ?? true) && (
                    <div>
                      <label className="block text-xs font-medium text-[#232923] dark:text-[#F5F1E8] mb-1.5">
                        Current Password
                      </label>
                      <input
                        type={showPasswordFields ? 'text' : 'password'}
                        value={currentPassword}
                        onChange={(e) => setCurrentPassword(e.target.value)}
                        className="w-full px-3.5 py-2.5 min-h-[44px] rounded-[3px] bg-[#F5F1E8] dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] text-sm text-[#232923] dark:text-[#F5F1E8] focus:outline-none focus:border-[#23483E]"
                      />
                    </div>
                  )}

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div>
                      <label className="block text-xs font-medium text-[#232923] dark:text-[#F5F1E8] mb-1.5">
                        New Password
                      </label>
                      <input
                        type={showPasswordFields ? 'text' : 'password'}
                        value={newPassword}
                        onChange={(e) => setNewPassword(e.target.value)}
                        className="w-full px-3.5 py-2.5 min-h-[44px] rounded-[3px] bg-[#F5F1E8] dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] text-sm text-[#232923] dark:text-[#F5F1E8] focus:outline-none focus:border-[#23483E]"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-[#232923] dark:text-[#F5F1E8] mb-1.5">
                        Confirm New Password
                      </label>
                      <input
                        type={showPasswordFields ? 'text' : 'password'}
                        value={confirmNewPassword}
                        onChange={(e) => setConfirmNewPassword(e.target.value)}
                        className="w-full px-3.5 py-2.5 min-h-[44px] rounded-[3px] bg-[#F5F1E8] dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] text-sm text-[#232923] dark:text-[#F5F1E8] focus:outline-none focus:border-[#23483E]"
                      />
                    </div>
                  </div>

                  <div className="flex justify-end pt-2">
                    <Button
                      type="submit"
                      variant="primary"
                      isLoading={isUpdatingPassword}
                      icon={<Lock className="w-4 h-4" />}
                    >
                      Update Password
                    </Button>
                  </div>
                </form>
              )}
            </div>
          </div>
        </div>
      </PullToRefresh>
    </AppShell>
  );
};
