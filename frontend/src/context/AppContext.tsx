import { ActivityBar } from '../components/ui/ActivityBar';
import React, { createContext, useContext, useState, useEffect, ReactNode, useCallback } from 'react';
import {
  ClothingItem,
  Occasion,
  Recommendation,
  User,
  UserSettings,
  Weather,
  GoogleCalendarStatus,
} from '../types';
import { api, ApiError, tokenStorage, apiCache } from '../services/api';
import { recommendationCache } from '../utils/recommendationCache';
import { clearSignedUrlCache } from '../utils/mediaDelivery';

export type WeatherStatus =
  | 'idle'
  | 'loading'
  | 'available'
  | 'permission_denied'
  | 'location_unavailable'
  | 'provider_unavailable';

export interface ToastMessage {
  id: string;
  message: string;
  type: 'success' | 'info' | 'heart' | 'save' | 'error';
}

interface AppContextType {
  currentUser: User | null;
  isAuthenticated: boolean;
  isBootstrapping: boolean;
  authError: string | null;
  login: (emailOrUsername: string, password: string) => Promise<void>;

  logout: () => Promise<void>;
  setCurrentUser: (u: User | null) => void;
  googleCalendarStatus: GoogleCalendarStatus | null;
  refreshGoogleCalendarStatus: () => Promise<GoogleCalendarStatus | null>;
  wardrobe: ClothingItem[];
  wardrobeLoading: boolean;
  wardrobeLoaded: boolean;
  wardrobeError: string | null;
  wardrobeAuthError: boolean;
  dailyFit: Recommendation | null;
  setDailyFit: React.Dispatch<React.SetStateAction<Recommendation | null>>;
  dailyFitHistory: Recommendation[];
  dailyFitError: string | null;
  isGeneratingDailyFit: boolean;
  generateDailyFit: (targetVariation?: number, targetOccasion?: Occasion) => Promise<Recommendation | null>;
  activeOccasion: string;
  setActiveOccasion: (occ: string) => Promise<Recommendation | null>;
  loadActiveDailyFit: (
    targetOccasion?: string,
    options?: { includeLuxury?: boolean; wardrobeGroup?: string }
  ) => Promise<Recommendation | null>;
  regenerateDailyFit: (
    targetOccasion?: string,
    excludedItemIds?: string[],
    options?: { includeLuxury?: boolean; wardrobeGroup?: string; customOccasion?: string }
  ) => Promise<Recommendation | null>;
  weather: Weather;
  weatherDisabled: boolean;
  weatherStatus: WeatherStatus;
  isWeatherLoading: boolean;
  weatherError: string | null;
  requestWeather: (options?: { force?: boolean; city?: string; useGps?: boolean }) => Promise<Weather | null>;
  isLiveLocation: boolean;
  liveCoordinates: { latitude: number; longitude: number } | null;
  toggleLiveLocation: (enable?: boolean) => Promise<boolean>;
  selectedCity: string;
  setSelectedCity: (city: string) => void;
  selectedOccasion: Occasion;
  setSelectedOccasion: (occ: Occasion) => void;
  userSettings: UserSettings;
  updateUserSettings: (s: UserSettings) => Promise<void>;
  theme: 'light' | 'dark' | 'system';
  setTheme: (t: 'light' | 'dark' | 'system') => void;
  toasts: ToastMessage[];
  showToast: (message: string, type?: 'success' | 'info' | 'heart' | 'save' | 'error') => void;
  dismissToast: (id: string) => void;

  // Actions — every mutation below persists through FastAPI into Neon.
  addClothingItem: (item: Omit<ClothingItem, 'id' | 'createdAt' | 'timesWorn'>) => Promise<ClothingItem>;
  updateClothingItem: (item: ClothingItem) => Promise<void>;
  deleteClothingItem: (id: string) => Promise<void>;
  deleteMultipleClothingItems: (ids: string[]) => Promise<{ deletedCount: number; failedCount: number }>;
  updateProfile: (data: {
    name?: string;
    avatar?: string;
    location?: string;
  }) => Promise<void>;
  wearDailyFit: () => Promise<void>;
  undoWearDailyFit: () => Promise<void>;
  cycleDailyFit: () => void;
  refreshData: (bypassCache?: boolean) => Promise<void>;
  refreshWardrobe: () => Promise<void>;
}

const INITIAL_WEATHER: Weather = {
  city: '',
  country: '',
  temp: 0,
  feelsLike: 0,
  condition: '',
  icon: '',
  humidity: 0,
  windSpeed: 0,
  uvIndex: 0,
  highTemp: 0,
  lowTemp: 0,
  summary: '',
};

const DEFAULT_SETTINGS: UserSettings = {
  account: { name: '', username: '', email: '', location: '' },
  preferences: {
    styles: ['Minimal'],
    preferredColors: ['Black'],
    avoidedColors: [],
    dislikedStyles: [],
    personalizationEnabled: true,
    diversityPreference: 'balanced',
    avoidRecentlyWornDays: 7,
    clothingSizes: { tops: '', bottoms: '', shoes: '' },
    favoriteCategories: [],
  },
  appearance: { theme: 'light' },
};

// Rendered only while the session is still being restored, so the shell never
// dereferences a null user.
const PLACEHOLDER_USER: User = {
  id: '',
  name: 'TailorBird',
  username: 'tailorbird',
  email: '',
  avatar: '',
  location: '',
  wardrobeCount: 0,
  isVerified: false,
  joinedDate: '',
  preferences: {
    styles: [],
    staplePieces: [],
    lifestyle: '',
    favoriteColors: [],
    climatePreference: 'Moderate',
    fitPreference: 'Classic / Regular',
  },
};

const AppContext = createContext<AppContextType | undefined>(undefined);

export const AppProvider: React.FC<{ children: ReactNode }> = ({ children }) => {
  const [currentUser, setCurrentUserState] = useState<User | null>(null);
  const [isBootstrapping, setIsBootstrapping] = useState(true);
  const [authError, setAuthError] = useState<string | null>(null);
  const [wardrobe, setWardrobe] = useState<ClothingItem[]>([]);
  const [wardrobeLoading, setWardrobeLoading] = useState<boolean>(false);
  const [wardrobeLoaded, setWardrobeLoaded] = useState<boolean>(false);
  const [wardrobeError, setWardrobeError] = useState<string | null>(null);
  const [wardrobeAuthError, setWardrobeAuthError] = useState<boolean>(false);
  const [dailyFitHistory, setDailyFitHistory] = useState<Recommendation[]>([]);
  const [dailyFitError, setDailyFitError] = useState<string | null>(null);
  const [userSettings, setUserSettings] = useState<UserSettings>(DEFAULT_SETTINGS);
  const [selectedCity, setSelectedCityState] = useState('');
  const [selectedOccasion, setSelectedOccasionState] = useState<Occasion>('Casual Daily');
  const [weather, setWeather] = useState<Weather>({ ...INITIAL_WEATHER });
  const [weatherStatus, setWeatherStatus] = useState<WeatherStatus>('idle');
  const [isWeatherLoading, setIsWeatherLoading] = useState<boolean>(false);
  const [weatherError, setWeatherError] = useState<string | null>(null);
  const [isGeneratingDailyFit, setIsGeneratingDailyFit] = useState<boolean>(false);
  const [isLiveLocation, setIsLiveLocation] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [liveCoordinates, setLiveCoordinates] = useState<{ latitude: number; longitude: number } | null>(null);
  const [dailyFitVariation, setDailyFitVariation] = useState<number>(0);
  const [dailyFit, setDailyFit] = useState<Recommendation | null>(null);
  const [activeOccasion, setActiveOccasionState] = useState<string>('Everyday');
  const [googleCalendarStatus, setGoogleCalendarStatus] = useState<GoogleCalendarStatus | null>(null);
  const refreshDataPromiseRef = React.useRef<{ epoch: number; promise: Promise<void> } | null>(null);
  const authEpochRef = React.useRef<number>(0);

  const refreshGoogleCalendarStatus = useCallback(async (): Promise<GoogleCalendarStatus | null> => {
    try {
      const status = await api.calendar.getGoogleCalendarStatus();
      setGoogleCalendarStatus(status);
      return status;
    } catch {
      return null;
    }
  }, []);

  // Theme state: support 'light' | 'dark' | 'system'
  const [theme, setThemeState] = useState<'light' | 'dark' | 'system'>(() => {
    return (localStorage.getItem('stylesphere_theme') as 'light' | 'dark' | 'system') || 'light';
  });

  const applyTheme = useCallback((targetTheme: 'light' | 'dark' | 'system') => {
    const isDark =
      targetTheme === 'dark' ||
      (targetTheme === 'system' && window.matchMedia('(prefers-color-scheme: dark)').matches);
    if (isDark) {
      document.documentElement.classList.add('dark');
    } else {
      document.documentElement.classList.remove('dark');
    }
  }, []);

  const setTheme = useCallback(
    (newTheme: 'light' | 'dark' | 'system') => {
      setThemeState(newTheme);
      try {
        localStorage.setItem('stylesphere_theme', newTheme);
      } catch {}
      applyTheme(newTheme);
    },
    [applyTheme]
  );

  useEffect(() => {
    applyTheme(theme);
    if (theme === 'system') {
      const mediaQuery = window.matchMedia('(prefers-color-scheme: dark)');
      const handleChange = () => applyTheme('system');
      mediaQuery.addEventListener('change', handleChange);
      return () => mediaQuery.removeEventListener('change', handleChange);
    }
  }, [theme, applyTheme]);

  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  // Toast dispatch
  const showToast = useCallback((message: string, type: 'success' | 'info' | 'heart' | 'save' | 'error' = 'info') => {
    const id = `toast_${Date.now()}_${Math.random().toString(36).substr(2, 4)}`;
    setToasts((prev) => [...prev, { id, message, type }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 3500);
  }, []);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const weatherVersion = React.useRef(0);
  const weatherSave = React.useRef(Promise.resolve());
  const weatherOff = React.useRef(false);
  const activeDailyFitPromiseRef = React.useRef<{ key: string; promise: Promise<Recommendation | null> } | null>(null);
  const weatherAutoFetchedRef = React.useRef<string | null>(null);

  const selectedCityRef = React.useRef<string>(selectedCity);
  selectedCityRef.current = selectedCity;
  const activeOccasionRef = React.useRef<string>(activeOccasion);
  activeOccasionRef.current = activeOccasion;
  const isLiveLocationRef = React.useRef<boolean>(isLiveLocation);
  isLiveLocationRef.current = isLiveLocation;
  const liveCoordinatesRef = React.useRef<{ latitude: number; longitude: number } | null>(liveCoordinates);
  liveCoordinatesRef.current = liveCoordinates;

  // Only the weather control owns the live forecast. Saved outfits may be days old.
  const clearWeather = useCallback(() => {
    weatherVersion.current++;
    setWeather({ ...INITIAL_WEATHER });
    setLiveCoordinates(null);
    setIsLiveLocation(false);
    setWeatherStatus('idle');
    setWeatherError(null);
    setIsWeatherLoading(false);
  }, []);

  const owner = currentUser?.id;
  const saveWeather = useCallback((mode: 'gps' | 'city' | 'off', city = '') => {
    const epoch = authEpochRef.current;
    if (owner) recommendationCache.invalidateUser(owner);
    weatherSave.current = weatherSave.current.then(async () => {
      if (epoch !== authEpochRef.current) return;
      await api.users.updateStylingProfile({ recommendation_settings: { weather_mode: mode, weather_city: city } });
      setCurrentUserState(user => user?.id === owner && user
        ? { ...user, weather_mode: mode, weather_city: city } : user);
    }).catch(() => {
      showToast('Weather changed locally only. Could not save your preference. Please retry.', 'error');
    });
    return weatherSave.current;
  }, [owner, showToast]);

  const requestWeather = useCallback(async (options?: {
    force?: boolean; city?: string; useGps?: boolean; restore?: boolean;
  }): Promise<Weather | null> => {
    const gps = options?.useGps ?? (!options?.city && isLiveLocationRef.current);
    const city = gps ? '' : (options?.city || selectedCityRef.current || currentUser?.location || '').trim();
    if (!owner || (!gps && !city)) {
      setWeatherStatus('location_unavailable');
      return null;
    }
    clearWeather();
    const version = weatherVersion.current;
    const stale = () => version !== weatherVersion.current;
    setIsWeatherLoading(true);
    setWeatherStatus('loading');
    try {
      let coords: GeolocationCoordinates | undefined;
      if (gps) {
        try {
          const pos = await new Promise<GeolocationPosition>((resolve, reject) => {
            navigator.geolocation.getCurrentPosition(resolve, reject, { timeout: 12000, maximumAge: 600000 });
          });
          if (stale()) return null;
          coords = pos.coords;
          setLiveCoordinates({ latitude: coords.latitude, longitude: coords.longitude });
          setIsLiveLocation(true);
        } catch {
          if (stale()) return null;
          setWeatherStatus('permission_denied');
          setWeatherError('Location unavailable. Enter a city or allow browser location access.');
          return null;
        }
      }
      weatherOff.current = false;
      if (!gps) setSelectedCityState(city);
      if (!options?.restore) await saveWeather(gps ? 'gps' : 'city', city);
      if (stale()) return null;
      const forecast = await api.weather.getCurrent(city || undefined, coords?.latitude, coords?.longitude);
      if (stale()) return null;
      if (!Number.isFinite(forecast.temp)) throw new Error('Missing weather data');
      setWeather(forecast);
      setWeatherStatus('available');
      return forecast;
    } catch {
      if (!stale()) {
        setWeatherStatus('provider_unavailable');
        setWeatherError('Weather unavailable. Retry or choose another city.');
      }
      return null;
    } finally {
      if (!stale()) setIsWeatherLoading(false);
    }
  }, [owner, currentUser?.location, clearWeather, saveWeather]);

  const setSelectedCity = useCallback((city: string) => {
    if (city.trim()) void requestWeather({ city });
  }, [requestWeather]);

  const toggleLiveLocation = useCallback(async (enable?: boolean) => {
    if (enable ?? !isLiveLocationRef.current) return Boolean(await requestWeather({ useGps: true }));
    weatherOff.current = true;
    clearWeather();
    setSelectedCityState(currentUser?.location || '');
    await saveWeather('off');
    return false;
  }, [clearWeather, requestWeather, saveWeather, currentUser?.location]);

  const isAuthenticated = currentUser !== null;

  const syncSettingsFromUser = useCallback((user: User) => {
    setUserSettings((prev) => ({
      ...prev,
      account: {
        name: user.name,
        username: user.username,
        email: user.email,
        location: user.location || '',
      },
      preferences: {
        ...prev.preferences,
        styles: user.preferences.styles,
        preferredColors: user.preferences.favoriteColors as UserSettings['preferences']['preferredColors'],
        avoidedColors: (user.preferences as any).avoided_colors || (user.preferences as any).disliked_colors || [],
        dislikedStyles: (user.preferences as any).disliked_styles || [],
        personalizationEnabled: (user.preferences as any).personalization_enabled !== false,
        diversityPreference: (user.preferences as any).diversity_preference || 'balanced',
        avoidRecentlyWornDays: (user.preferences as any).avoid_recently_worn_days || 7,
      },
    }));
  }, []);

  // Public setter so pages (Signup, Onboarding) can push a freshly loaded user
  // into shared state, keeping the settings form in sync.
  const setCurrentUser = useCallback(
    (user: User | null) => {
      setCurrentUserState(user);
      if (user) {
        syncSettingsFromUser(user);
      }
    },
    [syncSettingsFromUser]
  );

  // Fetch all persistent state from the backend (Neon via FastAPI).
  const refreshData = useCallback(async (bypassCache: boolean = false) => {
    if (bypassCache) {
      authEpochRef.current += 1;
      apiCache.invalidate('wardrobe');
      apiCache.invalidate('/auth/me');
    }
    const currentEpoch = authEpochRef.current;
    if (!bypassCache && refreshDataPromiseRef.current && refreshDataPromiseRef.current.epoch === currentEpoch) {
      return refreshDataPromiseRef.current.promise;
    }

    const p = (async () => {
      setWardrobeLoading(true);
      setWardrobeError(null);
      setWardrobeAuthError(false);
      try {
        // Fire auth.getMe() and wardrobe.list() in parallel for faster initial load
        const [userResult, wardrobeResult] = await Promise.allSettled([
          api.auth.getMe(),
          api.wardrobe.list(undefined, { bypassCache }),
        ]);
        if (authEpochRef.current !== currentEpoch) return;

        if (userResult.status === 'rejected') {
          throw userResult.reason;
        }
        const user = userResult.value;
        setCurrentUserState(user);
        syncSettingsFromUser(user);
        setAuthError(null);
        // Unblock shell immediately once authenticated user is known
        setIsBootstrapping(false);

        // Hydrate Google Calendar connection status in background without blocking
        api.calendar.getGoogleCalendarStatus().then((gcalStatus) => {
          if (authEpochRef.current !== currentEpoch) return;
          if (gcalStatus) setGoogleCalendarStatus(gcalStatus);
        }).catch(() => {});

        if (wardrobeResult.status === 'fulfilled') {
          setWardrobe(wardrobeResult.value);
          setWardrobeLoaded(true);
          setWardrobeError(null);
          setWardrobeAuthError(false);
        } else {
          const wErr: any = wardrobeResult.reason;
          const isAuthFail = wErr instanceof ApiError && (wErr.status === 401 || wErr.status === 403);
          setWardrobeAuthError(isAuthFail);
          setWardrobeError(
            isAuthFail
              ? 'Your session expired. Please sign in again to load your wardrobe.'
              : wErr?.message || 'Could not load your wardrobe items. Please retry.'
          );
          setWardrobeLoaded(true);
        }
      } catch (err) {
        if (authEpochRef.current !== currentEpoch) return;
        if (err instanceof ApiError && err.status === 401) {
          setCurrentUserState(null);
          setWardrobe([]);
          setWardrobeLoaded(false);
          setWardrobeAuthError(true);
          setDailyFit(null);
        } else {
          setWardrobeError('Could not reach TailorBird API server. Please retry.');
          showToast('Could not reach TailorBird servers. Please try again.', 'info');
        }
      } finally {
        if (authEpochRef.current === currentEpoch) {
          setWardrobeLoading(false);
          setIsBootstrapping(false);
          refreshDataPromiseRef.current = null;
        }
      }
    })();
    refreshDataPromiseRef.current = { epoch: currentEpoch, promise: p };
    return p;
  }, [showToast, syncSettingsFromUser]);

  const refreshWardrobe = useCallback(async () => {
    const currentEpoch = authEpochRef.current;
    setWardrobeLoading(true);
    setWardrobeError(null);
    setWardrobeAuthError(false);
    try {
      const items = await api.wardrobe.list(undefined, { bypassCache: true });
      if (authEpochRef.current !== currentEpoch) return;
      setWardrobe(items);
      setWardrobeLoaded(true);
      setWardrobeError(null);
    } catch (err: any) {
      if (authEpochRef.current !== currentEpoch) return;
      const isAuthFail = err instanceof ApiError && (err.status === 401 || err.status === 403);
      setWardrobeAuthError(isAuthFail);
      setWardrobeError(
        isAuthFail
          ? 'Your session expired. Please sign in again to view your wardrobe.'
          : err?.message || 'Failed to load wardrobe items. Please retry.'
      );
      setWardrobeLoaded(true);
    } finally {
      if (authEpochRef.current === currentEpoch) {
        setWardrobeLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    refreshData();
  }, [refreshData]);

  useEffect(() => {
    if (!owner) {
      weatherAutoFetchedRef.current = null;
      clearWeather();
      setSelectedCityState('');
      return;
    }
    if (weatherAutoFetchedRef.current === owner) return;
    weatherAutoFetchedRef.current = owner;
    clearWeather();
    const mode = currentUser?.weather_mode;
    weatherOff.current = mode === 'off';
    const city = (mode === 'city' && currentUser.weather_city) || currentUser?.location || '';
    setSelectedCityState(city);
    if (mode === 'gps') void requestWeather({ useGps: true, restore: true });
    else if (mode !== 'off' && city) void requestWeather({ city, restore: true });
  }, [owner, currentUser?.weather_mode, currentUser?.weather_city, currentUser?.location, requestWeather, clearWeather]);

  // User-initiated daily fit recommendation generation (no automatic fetch on mount)
  const generateDailyFit = useCallback(
    async (targetVariation?: number, targetOccasion?: Occasion): Promise<Recommendation | null> => {
      if (!isAuthenticated || wardrobe.length === 0) {
        setDailyFit(null);
        return null;
      }
      setIsGeneratingDailyFit(true);
      setDailyFitError(null);

      const variationToUse = targetVariation !== undefined ? targetVariation : dailyFitVariation;
      const occasionToUse = targetOccasion || selectedOccasion;

      const lat = isLiveLocation && liveCoordinates ? liveCoordinates.latitude : undefined;
      const lon = isLiveLocation && liveCoordinates ? liveCoordinates.longitude : undefined;
      const targetCity = weatherOff.current ? undefined : selectedCity.trim() || currentUser?.location?.trim() || undefined;

      try {
        const rec = await api.recommendations.getDailyFit(targetCity, occasionToUse, variationToUse, lat, lon);
        setDailyFit(rec);
        return rec;
      } catch (err: any) {
        const msg = err instanceof Error ? err.message : 'Daily Fit unavailable';
        setDailyFitError(msg);
        showToast(msg, 'info');
        return null;
      } finally {
        setIsGeneratingDailyFit(false);
      }
    },
    [
      isAuthenticated,
      wardrobe.length,
      dailyFitVariation,
      selectedOccasion,
      isLiveLocation,
      liveCoordinates,
      selectedCity,
      currentUser?.location,
      showToast,
    ]
  );

  const setSelectedOccasion = useCallback(
    (occ: Occasion) => {
      setSelectedOccasionState(occ);
      if (dailyFit) {
        generateDailyFit(dailyFitVariation, occ);
      }
    },
    [dailyFit, dailyFitVariation, generateDailyFit]
  );

  const cycleDailyFit = useCallback(() => {
    const nextVariation = dailyFitVariation + 1;
    setDailyFitVariation(nextVariation);
    generateDailyFit(nextVariation, selectedOccasion);
    showToast('Generated fresh combination', 'info');
  }, [dailyFitVariation, generateDailyFit, selectedOccasion, showToast]);

  // Load or restore active recommendation for a given occasion & target date
  const loadActiveDailyFit = useCallback(
    async (
      targetOccasion?: string,
      options?: { includeLuxury?: boolean; wardrobeGroup?: string }
    ): Promise<Recommendation | null> => {
      if (!currentUser || wardrobe.length === 0) {
        setDailyFit(null);
        return null;
      }
      const occ = targetOccasion || activeOccasionRef.current || 'Everyday';
      const todayStr = new Date().toISOString().split('T')[0];
      const hasCustomOpts = Boolean(options?.includeLuxury || options?.wardrobeGroup);
      const flightKey = `${currentUser.id}_${todayStr}_${occ}_${options?.includeLuxury ? 'lux' : 'std'}_${options?.wardrobeGroup || ''}`;

      // 1. Instant Cache check (only if default options)
      if (!hasCustomOpts) {
        const cached = recommendationCache.get(currentUser.id, todayStr, occ);
        if (cached) {
          setDailyFit(cached);
          setActiveOccasionState(occ);
          return cached;
        }
      }

      // 2. Deduplicate simultaneous in-flight requests
      if (activeDailyFitPromiseRef.current?.key === flightKey) {
        return activeDailyFitPromiseRef.current.promise;
      }

      setIsGeneratingDailyFit(true);
      setDailyFitError(null);

      const cityVal = weatherOff.current ? undefined : selectedCityRef.current.trim() || currentUser?.location?.trim() || undefined;
      const lat = isLiveLocationRef.current && liveCoordinatesRef.current ? liveCoordinatesRef.current.latitude : undefined;
      const lon = isLiveLocationRef.current && liveCoordinatesRef.current ? liveCoordinatesRef.current.longitude : undefined;

      const execPromise = (async (): Promise<Recommendation | null> => {
        try {
          // Single-request fetch: /recommendations/generate checks persisted daily cache & weekly plan server-side before generating
          const recs = await api.recommendations.generate({
            limit: 1,
            recommendationMode: 'occasion',
            occasion: occ,
            targetDate: todayStr,
            city: cityVal,
            weatherPreference: weatherOff.current ? 'ignore' : 'automatic',
            latitude: lat,
            longitude: lon,
            includeLuxury: options?.includeLuxury,
            wardrobeGroup: options?.wardrobeGroup,
          });
          if (recs && recs.length > 0) {
            if (!hasCustomOpts) {
              recommendationCache.set(currentUser.id, todayStr, occ, recs[0]);
            }
            setDailyFit(recs[0]);
            setActiveOccasionState(occ);
            return recs[0];
          }
          return null;
        } catch (err: any) {
          const msg = err instanceof Error ? err.message : 'Could not curate outfit';
          setDailyFitError(msg);
          return null;
        } finally {
          setIsGeneratingDailyFit(false);
          if (activeDailyFitPromiseRef.current?.key === flightKey) {
            activeDailyFitPromiseRef.current = null;
          }
        }
      })();

      activeDailyFitPromiseRef.current = { key: flightKey, promise: execPromise };
      return execPromise;
    },
    [currentUser?.id, wardrobe.length]
  );

  const setActiveOccasion = useCallback(
    async (occ: string): Promise<Recommendation | null> => {
      setActiveOccasionState(occ);
      return loadActiveDailyFit(occ);
    },
    [loadActiveDailyFit]
  );

  const regenerateDailyFit = useCallback(
    async (
      targetOccasion?: string,
      excludedItemIds?: string[],
      options?: { includeLuxury?: boolean; wardrobeGroup?: string; customOccasion?: string }
    ): Promise<Recommendation | null> => {
      if (!currentUser || wardrobe.length === 0) return null;
      const occ = targetOccasion || activeOccasionRef.current || 'Everyday';
      const todayStr = new Date().toISOString().split('T')[0];

      const cityVal = weatherOff.current ? undefined : selectedCityRef.current.trim() || currentUser?.location?.trim() || undefined;
      const lat = isLiveLocationRef.current && liveCoordinatesRef.current ? liveCoordinatesRef.current.latitude : undefined;
      const lon = isLiveLocationRef.current && liveCoordinatesRef.current ? liveCoordinatesRef.current.longitude : undefined;

      setIsGeneratingDailyFit(true);
      setDailyFitError(null);
      try {
        const recs = await api.recommendations.generate({
          limit: 1,
          recommendationMode: 'occasion',
          occasion: occ,
          customOccasion: options?.customOccasion,
          targetDate: todayStr,
          forceRegenerate: true,
          excludedItemIds: excludedItemIds || [],
          city: cityVal,
          weatherPreference: weatherOff.current ? 'ignore' : 'automatic',
          latitude: lat,
          longitude: lon,
          includeLuxury: options?.includeLuxury,
          wardrobeGroup: options?.wardrobeGroup,
        });
        if (recs && recs.length > 0) {
          if (!options?.includeLuxury && !options?.wardrobeGroup && !options?.customOccasion) {
            recommendationCache.set(currentUser.id, todayStr, occ, recs[0]);
          }
          setDailyFit(recs[0]);
          setActiveOccasionState(occ);
          if (recs[0].status === 'no_items' && options?.customOccasion) {
            showToast(recs[0].emptyReason?.message || `No eligible garments for "${options.customOccasion}".`, 'info');
          } else {
            showToast(
              options?.customOccasion ? `Curated look for "${options.customOccasion}"!` : `Fresh outfit curated for ${occ}!`,
              'success'
            );
          }
          return recs[0];
        }
        return null;
      } catch (err: any) {
        const msg = err instanceof Error ? err.message : 'Could not curate outfit';
        showToast(msg, 'info');
        setDailyFitError(msg);
        return null;
      } finally {
        setIsGeneratingDailyFit(false);
      }
    },
    [currentUser?.id, wardrobe.length, showToast]
  );

  // --- Auth ---------------------------------------------------------------
  const login = async (emailOrUsername: string, password: string) => {
    authEpochRef.current += 1;
    const loginEpoch = authEpochRef.current;
    refreshDataPromiseRef.current = null;
    activeDailyFitPromiseRef.current = null;
    weatherAutoFetchedRef.current = null;
    clearWeather();

    setAuthError(null);
    setWardrobe([]);
    setWardrobeLoaded(false);
    setWardrobeError(null);
    setWardrobeAuthError(false);
    setDailyFit(null);
    setDailyFitHistory([]);
    apiCache.clear();
    recommendationCache.clearAll();
    clearSignedUrlCache();

    try {
      sessionStorage.removeItem('tailorbird_onboarding_session');
    } catch {}
    try {
      await api.auth.login({ username_or_email: emailOrUsername.trim(), password });
      const user = await api.auth.getMe();
      if (authEpochRef.current !== loginEpoch) return;
      setCurrentUserState(user);
      syncSettingsFromUser(user);
      setIsBootstrapping(false);
      setWardrobeLoading(true);

      // Hydrate Google Calendar status in parallel without blocking login navigation
      api.calendar.getGoogleCalendarStatus().then((gcalStatus) => {
        if (authEpochRef.current !== loginEpoch) return;
        if (gcalStatus) setGoogleCalendarStatus(gcalStatus);
      }).catch(() => {});

      api.wardrobe
        .list(undefined, { bypassCache: true })
        .then((items) => {
          if (authEpochRef.current !== loginEpoch) return;
          setWardrobe(items);
          setWardrobeError(null);
          setWardrobeAuthError(false);
        })
        .catch((err) => {
          if (authEpochRef.current !== loginEpoch) return;
          setWardrobeError(err?.message || 'Failed to load your wardrobe. Please retry.');
        })
        .finally(() => {
          if (authEpochRef.current !== loginEpoch) return;
          setWardrobeLoaded(true);
          setWardrobeLoading(false);
        });
    } catch (err) {
      setWardrobeLoading(false);
      const message = err instanceof Error ? err.message : 'Login failed';
      setAuthError(message);
      throw err;
    }
  };

  const logout = async () => {
    if (signingOut) return;
    setSigningOut(true);
    authEpochRef.current += 1;
    refreshDataPromiseRef.current = null;
    activeDailyFitPromiseRef.current = null;
    weatherAutoFetchedRef.current = null;
    clearWeather();
    try {
      await api.auth.logout();
    } catch {
      // quiet fallback
    }
    try {
      sessionStorage.removeItem('tailorbird_onboarding_session');
    } catch {}
    tokenStorage.clear();
    apiCache.clear();
    recommendationCache.clearAll();
    clearSignedUrlCache();
    setCurrentUserState(null);
    setGoogleCalendarStatus(null);
    setWardrobe([]);
    setWardrobeLoaded(false);
    setWardrobeLoading(false);
    setWardrobeError(null);
    setWardrobeAuthError(false);
    setDailyFit(null);
    setDailyFitHistory([]);
    setSigningOut(false);
  };

  // Wardrobe actions (POST/PATCH/DELETE → Neon, no local fallback)
  const addClothingItem = async (itemData: Omit<ClothingItem, 'id' | 'createdAt' | 'timesWorn'>) => {
    const created = await api.wardrobe.create(itemData);
    setWardrobe((prev) => [created, ...prev]);
    if (currentUser) {
      recommendationCache.invalidateUser(currentUser.id);
    }
    showToast(`Added "${created.name}" to your wardrobe!`, 'success');
    return created;
  };

  const updateClothingItem = async (item: ClothingItem) => {
    const updated = await api.wardrobe.update(item.id, item);
    setWardrobe((prev) => prev.map((i) => (i.id === updated.id ? updated : i)));
    if (currentUser) {
      recommendationCache.invalidateUser(currentUser.id);
    }
    showToast(`Updated "${updated.name}"`, 'success');
  };

  const deleteClothingItem = async (id: string) => {
    const itemToDelete = wardrobe.find((i) => i.id === id);
    await api.wardrobe.delete(id);
    setWardrobe((prev) => prev.filter((i) => i.id !== id));
    if (currentUser) {
      setCurrentUserState({ ...currentUser, wardrobeCount: Math.max(0, (currentUser.wardrobeCount || 1) - 1) });
      recommendationCache.invalidateUser(currentUser.id);
    }
    showToast(`Removed "${itemToDelete?.name || 'Item'}" from wardrobe`, 'info');
  };

  const deleteMultipleClothingItems = async (ids: string[]) => {
    if (!ids.length) return { deletedCount: 0, failedCount: 0 };
    const res = await api.wardrobe.bulkDelete(ids);
    const deletedIds = new Set<string>(res.deleted_ids || []);
    const deletedCount = res.deleted_count ?? deletedIds.size;
    const failedCount = res.failed_count ?? (ids.length - deletedCount);

    if (deletedCount > 0) {
      setWardrobe((prev) => prev.filter((i) => !deletedIds.has(i.id)));
      if (currentUser) {
        setCurrentUserState({
          ...currentUser,
          wardrobeCount: Math.max(0, (currentUser.wardrobeCount || deletedCount) - deletedCount),
        });
        recommendationCache.invalidateUser(currentUser.id);
      }
    }
    if (failedCount === 0) {
      showToast(`Removed ${deletedCount} item${deletedCount === 1 ? '' : 's'} from wardrobe`, 'info');
    } else {
      showToast(`Removed ${deletedCount} item(s); ${failedCount} failed to delete.`, 'info');
    }
    return { deletedCount, failedCount };
  };

  const updateProfile = async (data: {
    name?: string;
    avatar?: string;
    location?: string;
  }) => {
    try {
      const updatedUser = await api.users.updateProfile({
        display_name: data.name,
        profile_image_url: data.avatar,
        location: data.location,
      });
      setCurrentUserState(updatedUser);
      syncSettingsFromUser(updatedUser);
      showToast('Profile updated successfully', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Could not update profile', 'info');
      throw err;
    }
  };

  // Daily fit actions (persists WearHistory + LearnedPreference + WearLog + laundry server-side)
  const wearDailyFit = async () => {
    if (!dailyFit) return;
    try {
      const wearRes = await api.recommendations.markWorn(dailyFit.id);
      if (wearRes?.laundry_notifications?.length) {
        wearRes.laundry_notifications.forEach((note: string) => showToast(note, 'info'));
      }
    } catch {
      try {
        const wearRes = await api.laundry.recordWear({
          outfit_id: dailyFit.outfit?.id,
          date: new Date().toISOString().split('T')[0],
          source: 'daily_fit',
        });
        if (wearRes?.laundry_notifications?.length) {
          wearRes.laundry_notifications.forEach((note: string) => showToast(note, 'info'));
        }
      } catch {
        // quiet fallback
      }
    }
    const updated: Recommendation = { ...dailyFit, wornStatus: 'worn' as const };
    setDailyFit(updated);
    if (currentUser) {
      const todayStr = new Date().toISOString().split('T')[0];
      recommendationCache.set(currentUser.id, todayStr, activeOccasion, updated);
    }
    setDailyFitHistory((prev) => [
      updated,
      ...prev.filter((h) => h.id !== dailyFit.id),
    ]);
    // Update local wardrobe wear counts immediately without forcing an extra full-wardrobe refetch
    const wornIds = new Set((dailyFit.outfit?.pieces || []).map((p) => p.id));
    if (wornIds.size > 0) {
      setWardrobe((prev) =>
        prev.map((item) =>
          wornIds.has(item.id)
            ? {
                ...item,
                timesWorn: (item.timesWorn || 0) + 1,
                wearCountSinceWash: (item.wearCountSinceWash ?? 0) + 1,
              }
            : item
        )
      );
      apiCache.invalidate('wardrobe');
    }
    showToast('Logged today’s fit! Wear count updated.', 'success');
  };

  const undoWearDailyFit = async () => {
    if (!dailyFit) return;
    const todayStr = new Date().toISOString().split('T')[0];
    try {
      await api.recommendations.undoWear(dailyFit.id);
    } catch {
      try {
        await api.laundry.undoWear({
          outfit_id: dailyFit.outfit?.id,
          date: todayStr,
        });
      } catch {
        // Fallback revert if local-only recommendation
      }
    }
    const updated: Recommendation = { ...dailyFit, wornStatus: 'suggested' as const };
    setDailyFit(updated);
    if (currentUser) {
      recommendationCache.set(currentUser.id, todayStr, activeOccasion, updated);
    }
    setDailyFitHistory((prev) => [
      updated,
      ...prev.filter((h) => h.id !== dailyFit.id),
    ]);
    const wornIds = new Set((dailyFit.outfit?.pieces || []).map((p) => p.id));
    if (wornIds.size > 0) {
      setWardrobe((prev) =>
        prev.map((item) =>
          wornIds.has(item.id)
            ? {
                ...item,
                timesWorn: Math.max(0, (item.timesWorn || 1) - 1),
                wearCountSinceWash: Math.max(0, (item.wearCountSinceWash ?? 1) - 1),
                laundryStatus: 'clean',
              }
            : item
        )
      );
      apiCache.invalidate('wardrobe');
    }
    showToast('Wear log undone. Outfit marked as not worn yet.', 'info');
  };

  // Settings — persisted through FastAPI into Neon (no localStorage).
  const updateUserSettings = async (newSettings: UserSettings) => {
    const previousUser = currentUser;
    if (!previousUser) {
      setUserSettings(newSettings);
      return;
    }

    try {
      const updatedUser = await api.users.updateProfile({
        display_name: newSettings.account.name,
        profile_image_url: previousUser.avatar,
        location: newSettings.account.location,
      });
      await api.users.updatePreferences({
        styles: newSettings.preferences.styles,
        favorite_colors: newSettings.preferences.preferredColors,
        avoided_colors: newSettings.preferences.avoidedColors || [],
        disliked_styles: newSettings.preferences.dislikedStyles || [],
        personalization_enabled: newSettings.preferences.personalizationEnabled !== false,
        diversity_preference: newSettings.preferences.diversityPreference || 'balanced',
        avoid_recently_worn_days: newSettings.preferences.avoidRecentlyWornDays || 7,
        preferred_categories: newSettings.preferences.favoriteCategories,
      });
      setUserSettings(newSettings);
      if (newSettings.appearance?.theme) {
        setTheme(newSettings.appearance.theme);
      }
      setCurrentUserState(updatedUser);
      showToast('Settings saved successfully', 'success');
    } catch (err) {
      // Roll back so the UI never diverges from Neon.
      if (previousUser) {
        setUserSettings((prev) => ({
          ...prev,
          account: {
            name: previousUser.name,
            username: previousUser.username,
            email: previousUser.email,
            location: previousUser.location || '',
          },
        }));
        setCurrentUserState(previousUser);
      }
      showToast(err instanceof Error ? err.message : 'Could not save settings.', 'info');
      throw err;
    }
  };

  return (
    <AppContext.Provider
      value={{
        currentUser,
        setCurrentUser,
        isAuthenticated,
        isBootstrapping,
        authError,
        login,
        logout,
        googleCalendarStatus,
        refreshGoogleCalendarStatus,
        wardrobe,
        wardrobeLoading,
        wardrobeLoaded,
        wardrobeError,
        wardrobeAuthError,
        dailyFit,
        setDailyFit,
        dailyFitHistory,
        dailyFitError,
        isGeneratingDailyFit,
        generateDailyFit,
        activeOccasion,
        setActiveOccasion,
        loadActiveDailyFit,
        regenerateDailyFit,
        weather,
        weatherDisabled: weatherOff.current,
        weatherStatus,
        isWeatherLoading,
        weatherError,
        requestWeather,
        isLiveLocation,
        liveCoordinates,
        toggleLiveLocation,
        selectedCity,
        setSelectedCity,
        selectedOccasion,
        setSelectedOccasion,
        userSettings,
        updateUserSettings,
        updateProfile,
        theme,
        setTheme,
        toasts,
        showToast,
        dismissToast,
        addClothingItem,
        updateClothingItem,
        deleteClothingItem,
        deleteMultipleClothingItems,
        wearDailyFit,
        undoWearDailyFit,
        cycleDailyFit,
        refreshData,
        refreshWardrobe,
      }}
    >
      <ActivityBar signingOut={signingOut} busy={isBootstrapping || isWeatherLoading || isGeneratingDailyFit || wardrobeLoading} />
      {children}
    </AppContext.Provider>
  );
};

export const useApp = () => {
  const context = useContext(AppContext);
  if (!context) {
    throw new Error('useApp must be used within an AppProvider');
  }
  return context;
};

/**
 * Returns the signed-in user as a non-nullable `User`.
 *
 * Authenticated screens (everything wrapped in `AppShell`) render only after
 * `refreshData()` resolves a session, so the value is guaranteed there. While
 * bootstrapping we hand back a neutral placeholder to keep rendering safe
 * instead of forcing every consumer to null-check.
 */
export const useCurrentUser = (): User => {
  const { currentUser } = useApp();
  return currentUser ?? PLACEHOLDER_USER;
};
