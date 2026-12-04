import React, { createContext, useContext, useState, useEffect, ReactNode, useCallback } from 'react';
import {
  ClothingItem,
  Collection,
  Notification,
  Occasion,
  Post,
  Recommendation,
  User,
  UserSettings,
  Weather,
  CreatePollPayload,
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
  register: (data: { name: string; username: string; email: string; password: string; gender?: string }) => Promise<void>;
  logout: () => Promise<void>;
  setCurrentUser: (u: User | null) => void;
  googleCalendarStatus: GoogleCalendarStatus | null;
  refreshGoogleCalendarStatus: () => Promise<GoogleCalendarStatus | null>;
  wardrobe: ClothingItem[];
  wardrobeLoading: boolean;
  wardrobeLoaded: boolean;
  wardrobeError: string | null;
  wardrobeAuthError: boolean;
  posts: Post[];
  collections: Collection[];
  notifications: Notification[];
  unreadNotifsCount: number;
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
  toggleLikePost: (postId: string) => Promise<void>;
  toggleSavePost: (postId: string) => Promise<void>;
  addCommentToPost: (postId: string, text: string) => Promise<void>;
  publishPost: (postData: {
    image: string;
    caption: string;
    tags: string[];
    occasion: Occasion;
    location?: string;
    taggedItemIds?: string[];
    poll?: CreatePollPayload;
  }) => Promise<Post>;
  deletePost: (postId: string) => Promise<void>;
  updateProfile: (data: {
    name?: string;
    bio?: string;
    avatar?: string;
    location?: string;
  }) => Promise<void>;
  toggleFollowUser: (userId: string) => Promise<boolean>;
  isFollowingUser: (userId: string) => boolean;
  followingIds: string[];
  wearDailyFit: () => Promise<void>;
  undoWearDailyFit: () => Promise<void>;
  cycleDailyFit: () => void;
  createCollection: (name: string, description?: string, coverImage?: string) => Promise<Collection>;
  markNotificationAsRead: (id: string) => Promise<void>;
  markAllNotificationsAsRead: () => Promise<void>;
  allCreators: User[];
  refreshData: (bypassCache?: boolean) => Promise<void>;
  refreshWardrobe: () => Promise<void>;
  unreadMessagesCount: number;
  refreshUnreadMessagesCount: () => Promise<void>;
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
  account: { name: '', username: '', email: '', bio: '', location: '' },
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
  notifications: { likes: true, comments: true, followers: true, dailyRecommendations: true, emailDigest: false },
  appearance: { theme: 'light' },
  privacy: { isPrivateAccount: false, showActivity: true, allowDirectMessages: true },
};

// Rendered only while the session is still being restored, so the shell never
// dereferences a null user.
const PLACEHOLDER_USER: User = {
  id: '',
  name: 'TailorBird',
  username: 'tailorbird',
  email: '',
  avatar: '',
  bio: '',
  location: '',
  followersCount: 0,
  followingCount: 0,
  postsCount: 0,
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
  const [posts, setPosts] = useState<Post[]>([]);
  const [collections, setCollections] = useState<Collection[]>([]);
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [dailyFitHistory, setDailyFitHistory] = useState<Recommendation[]>([]);
  const [dailyFitError, setDailyFitError] = useState<string | null>(null);
  const [followingIds, setFollowingIds] = useState<string[]>([]);
  const [userSettings, setUserSettings] = useState<UserSettings>(DEFAULT_SETTINGS);
  const [selectedCity, setSelectedCityState] = useState<string>(() => {
    return localStorage.getItem('stylesphere_selected_city') || '';
  });
  const [selectedOccasion, setSelectedOccasionState] = useState<Occasion>('Casual Daily');
  const [weather, setWeather] = useState<Weather>({ ...INITIAL_WEATHER });
  const [weatherStatus, setWeatherStatus] = useState<WeatherStatus>('idle');
  const [isWeatherLoading, setIsWeatherLoading] = useState<boolean>(false);
  const [weatherError, setWeatherError] = useState<string | null>(null);
  const [isGeneratingDailyFit, setIsGeneratingDailyFit] = useState<boolean>(false);
  const [isLiveLocation, setIsLiveLocation] = useState<boolean>(() => {
    return localStorage.getItem('stylesphere_live_location') === 'true';
  });
  const [liveCoordinates, setLiveCoordinates] = useState<{ latitude: number; longitude: number } | null>(null);
  const [dailyFitVariation, setDailyFitVariation] = useState<number>(0);
  const [dailyFit, setDailyFit] = useState<Recommendation | null>(null);
  const [activeOccasion, setActiveOccasionState] = useState<string>('Everyday');
  const [unreadMessagesCount, setUnreadMessagesCount] = useState<number>(0);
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

  const activeWeatherPromiseRef = React.useRef<Promise<Weather | null> | null>(null);
  const weatherCacheRef = React.useRef<{ weather: Weather; key: string; timestamp: number } | null>(null);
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

  const syncWeatherFromRecommendation = useCallback((rec: Recommendation | null) => {
    const ws = rec?.weatherStatus;
    if (!ws || ws.available !== true) return;
    setWeather((prev) => ({
      ...prev,
      city: ws.city || prev.city,
      temp: ws.temp ?? prev.temp,
      feelsLike: ws.feels_like ?? prev.feelsLike,
      humidity: ws.humidity ?? prev.humidity,
      condition: (ws.condition as Weather['condition']) || prev.condition,
      icon: (ws.icon as Weather['icon']) || prev.icon,
      uvIndex: ws.uv_index ?? prev.uvIndex,
      windSpeed: ws.wind_speed ?? prev.windSpeed,
      highTemp: ws.high_temp ?? prev.highTemp,
      lowTemp: ws.low_temp ?? prev.lowTemp,
    }));
    setWeatherStatus('available');
    setWeatherError(null);
  }, []);

  // User-controlled on-demand weather request with caching and deduplication
  const requestWeather = useCallback(
    async (options?: { force?: boolean; city?: string; useGps?: boolean }): Promise<Weather | null> => {
      let targetLat: number | undefined = undefined;
      let targetLon: number | undefined = undefined;

      if (options?.useGps) {
        if (!navigator.geolocation) {
          setWeatherStatus('permission_denied');
          setWeatherError('Geolocation is not supported by your browser.');
          showToast('Geolocation is not supported by your browser.', 'info');
          return null;
        }

        setIsWeatherLoading(true);
        setWeatherStatus('loading');
        try {
          const pos = await new Promise<GeolocationPosition>((resolve, reject) => {
            navigator.geolocation.getCurrentPosition(resolve, reject, {
              timeout: 10000,
              maximumAge: 300000,
              enableHighAccuracy: false,
            });
          });
          targetLat = pos.coords.latitude;
          targetLon = pos.coords.longitude;
          setLiveCoordinates({ latitude: targetLat, longitude: targetLon });
          setIsLiveLocation(true);
          try {
            localStorage.setItem('stylesphere_live_location', 'true');
          } catch {}
        } catch (geoErr: any) {
          setIsLiveLocation(false);
          setLiveCoordinates(null);
          try {
            localStorage.setItem('stylesphere_live_location', 'false');
          } catch {}
          const isDenied = geoErr?.code === 1;
          setWeatherStatus(isDenied ? 'permission_denied' : 'location_unavailable');
          const deniedMsg = isDenied
            ? 'Location permission is blocked in your browser. Click the lock/location icon in your address bar to allow location, or search a city manually.'
            : geoErr?.code === 2
              ? 'Device location is temporarily unavailable. Please try again or search a city manually.'
              : 'Location request timed out. Please try again or search a city manually.';
          setWeatherError(deniedMsg);
          setIsWeatherLoading(false);
          showToast(deniedMsg, 'info');
          return null;
        }
      } else if (isLiveLocation && liveCoordinates) {
        targetLat = liveCoordinates.latitude;
        targetLon = liveCoordinates.longitude;
      }

      const targetCity =
        options?.city?.trim() ||
        (targetLat === undefined
          ? selectedCity.trim() || currentUser?.location?.trim() || userSettings?.account?.location?.trim()
          : undefined);

      if (targetLat === undefined && !targetCity) {
        setWeatherStatus('location_unavailable');
        setWeatherError('Location not set. Please select a city or enable GPS.');
        return null;
      }

      const locationKey =
        targetLat !== undefined
          ? `geo_${targetLat.toFixed(3)}_${targetLon?.toFixed(3)}`
          : `city_${targetCity?.toLowerCase()}`;
      const now = Date.now();
      const CACHE_TTL_MS = 15 * 60 * 1000;

      if (
        !options?.force &&
        weatherCacheRef.current &&
        weatherCacheRef.current.key === locationKey &&
        now - weatherCacheRef.current.timestamp < CACHE_TTL_MS
      ) {
        setWeather(weatherCacheRef.current.weather);
        setWeatherStatus('available');
        setWeatherError(null);
        return weatherCacheRef.current.weather;
      }

      if (activeWeatherPromiseRef.current) {
        return activeWeatherPromiseRef.current;
      }

      setIsWeatherLoading(true);
      setWeatherStatus('loading');
      setWeatherError(null);

      const fetchPromise = (async () => {
        try {
          const w = await api.weather.getCurrent(targetCity, targetLat, targetLon);
          setWeather(w);
          setWeatherStatus('available');
          setWeatherError(null);
          weatherCacheRef.current = { weather: w, key: locationKey, timestamp: Date.now() };
          if (w.city && w.city !== selectedCity) {
            setSelectedCityState(w.city);
          }
          return w;
        } catch (err: any) {
          const errorMsg = err instanceof Error ? err.message : 'Live weather temporarily unavailable';
          setWeatherStatus('provider_unavailable');
          setWeatherError(errorMsg);
          return null;
        } finally {
          setIsWeatherLoading(false);
          activeWeatherPromiseRef.current = null;
        }
      })();

      activeWeatherPromiseRef.current = fetchPromise;
      return fetchPromise;
    },
    [isLiveLocation, liveCoordinates, selectedCity, currentUser?.location, userSettings?.account?.location, showToast]
  );

  const setSelectedCity = useCallback(
    (city: string) => {
      const clean = city.trim();
      setSelectedCityState(clean);
      try {
        if (clean) {
          localStorage.setItem('stylesphere_selected_city', clean);
        } else {
          localStorage.removeItem('stylesphere_selected_city');
        }
      } catch {}
      if (isLiveLocation) {
        setIsLiveLocation(false);
        setLiveCoordinates(null);
        try {
          localStorage.setItem('stylesphere_live_location', 'false');
        } catch {}
      }
      if (clean && weatherStatus !== 'idle') {
        requestWeather({ force: true, city: clean });
      }
    },
    [isLiveLocation, requestWeather, weatherStatus]
  );

  const toggleLiveLocation = useCallback(
    async (enable?: boolean): Promise<boolean> => {
      const shouldEnable = enable !== undefined ? enable : !isLiveLocation;
      if (!shouldEnable) {
        setIsLiveLocation(false);
        setLiveCoordinates(null);
        try {
          localStorage.setItem('stylesphere_live_location', 'false');
        } catch {}
        showToast('Live GPS disabled. Using manual city selection.', 'info');
        return false;
      }

      if (!navigator.geolocation) {
        showToast('Geolocation is not supported by your browser.', 'info');
        return false;
      }

      setIsWeatherLoading(true);
      setWeatherStatus('loading');
      setWeatherError(null);
      return new Promise<boolean>((resolve) => {
        navigator.geolocation.getCurrentPosition(
          async (position) => {
            const coords = {
              latitude: position.coords.latitude,
              longitude: position.coords.longitude,
            };
            setLiveCoordinates(coords);
            setIsLiveLocation(true);
            try {
              localStorage.setItem('stylesphere_live_location', 'true');
            } catch {}
            try {
              const w = await api.weather.getCurrent(undefined, coords.latitude, coords.longitude);
              setWeather(w);
              if (w.city) {
                setSelectedCityState(w.city);
              }
              setWeatherStatus('available');
              setWeatherError(null);
              showToast(`Live GPS active: ${w.city} (${w.temp}°C)`, 'success');
              resolve(true);
            } catch (err) {
              setWeatherStatus('provider_unavailable');
              setWeatherError(err instanceof Error ? err.message : 'Could not fetch live GPS weather');
              showToast('Failed to fetch live GPS weather', 'info');
              resolve(false);
            } finally {
              setIsWeatherLoading(false);
            }
          },
          (error) => {
            setIsLiveLocation(false);
            setLiveCoordinates(null);
            try {
              localStorage.setItem('stylesphere_live_location', 'false');
            } catch {}
            setIsWeatherLoading(false);
            const isDenied = error.code === error.PERMISSION_DENIED;
            setWeatherStatus(isDenied ? 'permission_denied' : 'location_unavailable');
            let message =
              'Location permission is blocked in your browser. Click the lock/location icon in the address bar to allow location, or search a city manually.';
            if (error.code === error.POSITION_UNAVAILABLE) {
              message = 'Device location is temporarily unavailable. Please try again or search a city manually.';
            } else if (error.code === error.TIMEOUT) {
              message = 'Location request timed out. Please try again or search a city manually.';
            }
            setWeatherError(message);
            showToast(message, 'info');
            resolve(false);
          },
          { timeout: 10000, maximumAge: 300000, enableHighAccuracy: false }
        );
      });
    },
    [isLiveLocation, showToast]
  );

  const isAuthenticated = currentUser !== null;

  const syncSettingsFromUser = useCallback((user: User) => {
    setUserSettings((prev) => ({
      ...prev,
      account: {
        name: user.name,
        username: user.username,
        email: user.email,
        bio: user.bio,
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
    // If user has a saved location in profile and GPS is not active, use it
    if (user.location && !localStorage.getItem('stylesphere_selected_city') && localStorage.getItem('stylesphere_live_location') !== 'true') {
      setSelectedCityState(user.location);
    }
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
      apiCache.invalidate('post');
      apiCache.invalidate('saved');
      apiCache.invalidate('notification');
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
        const user = await api.auth.getMe();
        if (authEpochRef.current !== currentEpoch) return;
        setCurrentUserState(user);
        syncSettingsFromUser(user);
        setAuthError(null);
        // Unblock shell immediately once authenticated user is known
        setIsBootstrapping(false);

        // Fire non-critical social/notification/calendar hydration in background Wave 2
        // without blocking wardrobe, Daily Fit, or Weekly Planner page rendering
        Promise.allSettled([
          api.posts.listFeed(),
          api.saved.listCollections(),
          api.notifications.list(),
          api.social.getFollowing(user.id),
          api.calendar.getGoogleCalendarStatus(),
        ]).then(([feedRes, colsRes, notifsRes, followingRes, gcalRes]) => {
          if (authEpochRef.current !== currentEpoch) return;
          if (feedRes.status === 'fulfilled') setPosts(feedRes.value);
          if (colsRes.status === 'fulfilled') setCollections(colsRes.value);
          if (notifsRes.status === 'fulfilled') setNotifications(notifsRes.value);
          if (followingRes.status === 'fulfilled') setFollowingIds(followingRes.value.map((u) => u.id));
          if (gcalRes.status === 'fulfilled' && gcalRes.value) setGoogleCalendarStatus(gcalRes.value);
        });

        // Critical Wave 1: Load wardrobe immediately for recommendation & closet pages
        try {
          const items = await api.wardrobe.list(undefined, { bypassCache });
          if (authEpochRef.current !== currentEpoch) return;
          setWardrobe(items);
          setWardrobeLoaded(true);
          setWardrobeError(null);
          setWardrobeAuthError(false);
        } catch (wErr: any) {
          if (authEpochRef.current !== currentEpoch) return;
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
          setPosts([]);
          setCollections([]);
          setNotifications([]);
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

  // Auto-fetch live weather ONCE per authenticated user session when GPS is enabled/granted or city is saved
  useEffect(() => {
    if (!currentUser?.id) {
      weatherAutoFetchedRef.current = null;
      return;
    }
    if (weatherAutoFetchedRef.current === currentUser.id) return;
    weatherAutoFetchedRef.current = currentUser.id;

    if (isLiveLocationRef.current) {
      requestWeather({ useGps: true });
      return;
    }

    const hasCity = Boolean(selectedCityRef.current.trim() || currentUser.location?.trim());
    if (hasCity) {
      requestWeather();
      return;
    }

    // If browser location permission is already granted, auto-fetch current location weather
    if (typeof navigator !== 'undefined' && navigator.permissions?.query) {
      navigator.permissions
        .query({ name: 'geolocation' as PermissionName })
        .then((perm) => {
          if (perm.state === 'granted') {
            requestWeather({ useGps: true });
          } else {
            setWeatherStatus('location_unavailable');
          }
        })
        .catch(() => {
          setWeatherStatus('location_unavailable');
        });
    } else {
      setWeatherStatus('location_unavailable');
    }
  }, [currentUser?.id, currentUser?.location, requestWeather]);

  // Messages feature is deprecated; retain no-op stub for AppContext type compatibility
  const refreshUnreadMessagesCount = useCallback(async () => {
    setUnreadMessagesCount(0);
  }, []);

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
      const targetCity = selectedCity.trim() || currentUser?.location?.trim() || undefined;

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
          syncWeatherFromRecommendation(cached);
          return cached;
        }
      }

      // 2. Deduplicate simultaneous in-flight requests
      if (activeDailyFitPromiseRef.current?.key === flightKey) {
        return activeDailyFitPromiseRef.current.promise;
      }

      setIsGeneratingDailyFit(true);
      setDailyFitError(null);

      const cityVal = selectedCityRef.current.trim() || currentUser?.location?.trim() || undefined;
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
            syncWeatherFromRecommendation(recs[0]);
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
    [currentUser?.id, wardrobe.length, syncWeatherFromRecommendation]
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

      const cityVal = selectedCityRef.current.trim() || currentUser?.location?.trim() || undefined;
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
          syncWeatherFromRecommendation(recs[0]);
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
    [currentUser?.id, wardrobe.length, showToast, syncWeatherFromRecommendation]
  );

  // --- Auth ---------------------------------------------------------------
  const login = async (emailOrUsername: string, password: string) => {
    authEpochRef.current += 1;
    const loginEpoch = authEpochRef.current;
    refreshDataPromiseRef.current = null;
    activeDailyFitPromiseRef.current = null;
    weatherAutoFetchedRef.current = null;
    weatherCacheRef.current = null;

    setAuthError(null);
    setWardrobe([]);
    setWardrobeLoaded(false);
    setWardrobeError(null);
    setWardrobeAuthError(false);
    setPosts([]);
    setCollections([]);
    setNotifications([]);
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

      // Hydrate wardrobe and social data in parallel without blocking login navigation
      Promise.allSettled([
        api.posts.listFeed(),
        api.saved.listCollections(),
        api.notifications.list(),
        api.social.getFollowing(user.id),
        api.calendar.getGoogleCalendarStatus(),
      ]).then(([feedRes, colsRes, notifsRes, followingRes, gcalRes]) => {
        if (authEpochRef.current !== loginEpoch) return;
        if (feedRes.status === 'fulfilled') setPosts(feedRes.value);
        if (colsRes.status === 'fulfilled') setCollections(colsRes.value);
        if (notifsRes.status === 'fulfilled') setNotifications(notifsRes.value);
        if (followingRes.status === 'fulfilled') setFollowingIds(followingRes.value.map((u) => u.id));
        if (gcalRes.status === 'fulfilled' && gcalRes.value) setGoogleCalendarStatus(gcalRes.value);
      });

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

  const register = async (data: { name: string; username: string; email: string; password: string; gender?: string }) => {
    authEpochRef.current += 1;
    const regEpoch = authEpochRef.current;
    refreshDataPromiseRef.current = null;
    activeDailyFitPromiseRef.current = null;
    weatherAutoFetchedRef.current = null;
    weatherCacheRef.current = null;

    setAuthError(null);
    setWardrobe([]);
    setWardrobeLoaded(false);
    setWardrobeError(null);
    setWardrobeAuthError(false);
    setPosts([]);
    setCollections([]);
    setNotifications([]);
    setDailyFit(null);
    setDailyFitHistory([]);
    apiCache.clear();
    recommendationCache.clearAll();
    clearSignedUrlCache();

    try {
      await api.auth.register({
        username: data.username.trim(),
        email: data.email.trim().toLowerCase(),
        password: data.password,
        display_name: data.name.trim(),
      });
      if (data.gender) {
        await api.users.updateProfile({ gender: data.gender }).catch(() => {});
      }
      try {
        sessionStorage.setItem('tailorbird_onboarding_session', 'true');
        localStorage.removeItem('tailorbird:tutorial_completed');
      } catch {}
      const user = await api.auth.getMe();
      if (authEpochRef.current !== regEpoch) return;
      setCurrentUserState(user);
      syncSettingsFromUser(user);

      setWardrobeLoading(true);
      const [wardrobeRes] = await Promise.all([
        api.wardrobe
          .list(undefined, { bypassCache: true })
          .then((items) => ({ ok: true as const, items }))
          .catch((err) => ({ ok: false as const, err })),
        api.posts.listFeed().then(setPosts).catch(() => {}),
        api.saved.listCollections().then(setCollections).catch(() => {}),
        api.notifications.list().then(setNotifications).catch(() => {}),
        api.social.getFollowing(user.id).then((users) => setFollowingIds(users.map((u) => u.id))).catch(() => {}),
      ]);

      if (authEpochRef.current !== regEpoch) return;
      if (wardrobeRes.ok) {
        setWardrobe(wardrobeRes.items);
        setWardrobeError(null);
      } else {
        setWardrobeError(wardrobeRes.err?.message || 'Failed to load wardrobe.');
      }
      setWardrobeLoaded(true);
      setWardrobeLoading(false);
      setIsBootstrapping(false);
    } catch (err) {
      setWardrobeLoading(false);
      const message = err instanceof Error ? err.message : 'Signup failed';
      setAuthError(message);
      throw err;
    }
  };

  const logout = async () => {
    authEpochRef.current += 1;
    refreshDataPromiseRef.current = null;
    activeDailyFitPromiseRef.current = null;
    weatherAutoFetchedRef.current = null;
    weatherCacheRef.current = null;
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
    setPosts([]);
    setCollections([]);
    setNotifications([]);
    setDailyFit(null);
    setDailyFitHistory([]);
    setFollowingIds([]);
    setUnreadMessagesCount(0);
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

  // Feed Actions (optimistic UI + backend write; rollback on failure)
  const toggleLikePost = async (postId: string) => {
    const target = posts.find((p) => p.id === postId);
    const willBeLiked = target ? !target.isLiked : true;
    setPosts((prev) =>
      prev.map((post) =>
        post.id === postId
          ? {
              ...post,
              isLiked: willBeLiked,
              likesCount: willBeLiked ? post.likesCount + 1 : Math.max(0, post.likesCount - 1),
            }
          : post
      )
    );
    if (willBeLiked) showToast('Liked outfit ✨', 'heart');
    try {
      if (willBeLiked) {
        await api.posts.toggleLike(postId);
      } else {
        await api.posts.unlike(postId);
      }
    } catch {
      // Roll back so UI never diverges from Neon.
      setPosts((prev) =>
        prev.map((post) =>
          post.id === postId
            ? {
                ...post,
                isLiked: !willBeLiked,
                likesCount: !willBeLiked ? post.likesCount + 1 : Math.max(0, post.likesCount - 1),
              }
            : post
        )
      );
      showToast('Could not update like. Please try again.', 'info');
      throw new Error('like-failed');
    }
  };

  const toggleSavePost = async (postId: string) => {
    const target = posts.find((p) => p.id === postId);
    const willBeSaved = target ? !target.isSaved : true;
    setPosts((prev) =>
      prev.map((post) =>
        post.id === postId
          ? {
              ...post,
              isSaved: willBeSaved,
              savesCount: willBeSaved ? post.savesCount + 1 : Math.max(0, post.savesCount - 1),
            }
          : post
      )
    );
    if (willBeSaved) {
      showToast('Saved to your moodboard bookmark', 'save');
    } else {
      showToast('Removed from saved items', 'save');
    }
    try {
      if (willBeSaved) {
        await api.saved.savePost(postId);
      } else {
        await api.saved.unsavePost(postId);
      }
    } catch {
      setPosts((prev) =>
        prev.map((post) =>
          post.id === postId
            ? {
                ...post,
                isSaved: !willBeSaved,
                savesCount: !willBeSaved ? post.savesCount + 1 : Math.max(0, post.savesCount - 1),
              }
            : post
        )
      );
      showToast('Could not update saved items. Please try again.', 'info');
      throw new Error('save-failed');
    }
  };

  const addCommentToPost = async (postId: string, text: string) => {
    if (!text.trim()) return;
    const created = await api.posts.addComment(postId, text.trim());

    setPosts((prev) => {
      const updated = prev.map((post) => {
        if (post.id === postId) {
          const newComment = {
            id: String(created.id || `comm_${Date.now()}`),
            postId,
            user: {
              id: currentUser?.id || '',
              name: currentUser?.name || 'You',
              username: currentUser?.username || 'you',
              avatar: currentUser?.avatar || '',
            },
            text: created.text || text.trim(),
            createdAt: 'Just now',
            likesCount: 0,
          };
          const comments = [newComment, ...(post.comments || [])];
          return {
            ...post,
            comments,
            commentsCount: comments.length,
          };
        }
        return post;
      });
      return updated;
    });
    showToast('Comment posted', 'success');
  };

  // Posts actions
  const publishPost = async (postData: {
    image: string;
    caption: string;
    tags: string[];
    occasion: Occasion;
    location?: string;
    taggedItemIds?: string[];
    poll?: CreatePollPayload;
  }): Promise<Post> => {
    const created = await api.posts.create({
      caption: postData.caption,
      image_url: postData.image,
      location: postData.location,
      occasion: postData.occasion,
      tags: postData.tags,
      tagged_item_ids: postData.taggedItemIds || [],
      poll: postData.poll,
    });
    setPosts((prev) => [created, ...prev]);
    showToast('Your outfit post is live on TailorBird!', 'success');
    return created;
  };

  const deletePost = async (postId: string) => {
    try {
      await api.posts.delete(postId);
      setPosts((prev) => prev.filter((p) => p.id !== postId));
      showToast('Post deleted successfully', 'info');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to delete post', 'info');
      throw err;
    }
  };

  const updateProfile = async (data: {
    name?: string;
    bio?: string;
    avatar?: string;
    location?: string;
  }) => {
    try {
      const updatedUser = await api.users.updateProfile({
        display_name: data.name,
        bio: data.bio,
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

  // Follow actions (persisted in Neon `follows`)
  const toggleFollowUser = async (userId: string) => {
    const isCurrentlyFollowing = followingIds.includes(userId);
    const prevFollowingIds = [...followingIds];
    const prevFollowingCount = currentUser?.followingCount ?? 0;

    // Optimistic UI updates
    setFollowingIds((prev) =>
      isCurrentlyFollowing ? prev.filter((id) => id !== userId) : [...prev, userId]
    );
    if (currentUser) {
      setCurrentUserState((prev) =>
        prev
          ? {
              ...prev,
              followingCount: Math.max(0, prev.followingCount + (isCurrentlyFollowing ? -1 : 1)),
            }
          : prev
      );
    }

    try {
      if (isCurrentlyFollowing) {
        await api.social.unfollow(userId);
        showToast('Unfollowed', 'info');
        return false;
      } else {
        await api.social.follow(userId);
        showToast('Followed creator', 'info');
        return true;
      }
    } catch (err) {
      // Rollback on failure
      setFollowingIds(prevFollowingIds);
      if (currentUser) {
        setCurrentUserState((prev) =>
          prev ? { ...prev, followingCount: prevFollowingCount } : prev
        );
      }
      showToast(err instanceof Error ? err.message : 'Follow action failed', 'info');
      throw err;
    }
  };

  const isFollowingUser = (userId: string) => {
    return followingIds.includes(userId);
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

  // Collections (persisted in Neon)
  const createCollection = async (name: string, description?: string, coverImage?: string) => {
    const col = await api.saved.createCollection(name, description);
    setCollections((prev) => [col, ...prev]);
    showToast(`Collection "${name}" created!`, 'success');
    return col;
  };

  // Notifications (persisted in Neon)
  const markNotificationAsRead = async (id: string) => {
    await api.notifications.markRead(id);
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, isRead: true } : n)));
  };

  const markAllNotificationsAsRead = async () => {
    await api.notifications.markAllRead();
    setNotifications((prev) => prev.map((n) => ({ ...n, isRead: true })));
    showToast('All notifications marked as read', 'info');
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
        bio: newSettings.account.bio,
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
            bio: previousUser.bio,
            location: previousUser.location || '',
          },
        }));
        setCurrentUserState(previousUser);
      }
      showToast(err instanceof Error ? err.message : 'Could not save settings.', 'info');
      throw err;
    }
  };

  const unreadNotifsCount = notifications.filter((n) => !n.isRead).length;

  return (
    <AppContext.Provider
      value={{
        currentUser,
        setCurrentUser,
        isAuthenticated,
        isBootstrapping,
        authError,
        login,
        register,
        logout,
        googleCalendarStatus,
        refreshGoogleCalendarStatus,
        wardrobe,
        wardrobeLoading,
        wardrobeLoaded,
        wardrobeError,
        wardrobeAuthError,
        posts,
        collections,
        notifications,
        unreadNotifsCount,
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
        toggleLikePost,
        toggleSavePost,
        addCommentToPost,
        publishPost,
        deletePost,
        toggleFollowUser,
        isFollowingUser,
        followingIds,
        wearDailyFit,
        undoWearDailyFit,
        cycleDailyFit,
        createCollection,
        markNotificationAsRead,
        markAllNotificationsAsRead,
        allCreators: [],
        refreshData,
        refreshWardrobe,
        unreadMessagesCount,
        refreshUnreadMessagesCount,
      }}
    >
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
