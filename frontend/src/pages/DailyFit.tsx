import React, { useState, useEffect, useCallback, useRef, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion, AnimatePresence, useReducedMotion } from 'framer-motion';
import {
  Check,
  Bookmark,
  RefreshCw,
  Calendar as CalendarIcon,
  SunMedium,
  Shirt,
  Sparkles,
  ArrowRight,
  RotateCcw,
  MapPin,
  Plus,
  Umbrella,
  CloudRain,
  Cloud,
  Glasses,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { Button } from '../components/ui/Button';
import { OutfitComposition, OutfitPieceItem } from '../components/outfit/OutfitComposition';
import { useApp, useCurrentUser } from '../context/AppContext';
import { Recommendation, WeeklyPlan, WeeklyPlanDay } from '../types';
import { api, apiCache } from '../services/api';
import { getGarmentCategoryLabel } from '../utils/garmentName';
import { resolveImageUrl, FALLBACK_POST_IMAGE } from '../utils/imageUrl';
import { cn } from '../utils/cn';

export const OCCASIONS_FULL_LIST = [
  'Casual',
  'Office',
  'Business',
  'Party',
  'Wedding',
  'Festival',
  'Travel',
  'Formal',
] as const;

const EXPLORE_OCCASIONS: { label: string; value: string }[] = [
  { label: 'Casual', value: 'Casual Outing' },
  { label: 'Office', value: 'Office' },
  { label: 'Business', value: 'Business Meeting' },
  { label: 'Party', value: 'Party & Night Out' },
  { label: 'Wedding', value: 'Wedding' },
  { label: 'Festival', value: 'Festival & Cultural' },
  { label: 'Travel', value: 'Travel & Airport' },
  { label: 'Formal', value: 'Formal Event' },
];

function getLocalDateStr(d: Date = new Date()): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function getMondayOfWeekStr(d: Date = new Date()): string {
  const copy = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const dayOfWeek = copy.getDay(); // 0 = Sun, 1 = Mon...
  const diffToMon = dayOfWeek === 0 ? -6 : 1 - dayOfWeek;
  copy.setDate(copy.getDate() + diffToMon);
  return getLocalDateStr(copy);
}

function formatReadableDate(dateStr: string): string {
  const [y, m, d] = dateStr.split('-').map(Number);
  const dt = new Date(y, (m || 1) - 1, d || 1);
  return dt.toLocaleDateString(undefined, {
    weekday: 'long',
    month: 'short',
    day: 'numeric',
  });
}

export const DailyFit: React.FC = () => {
  const {
    weather,
    weatherStatus,
    isWeatherLoading,
    requestWeather,
    toggleLiveLocation,
    wardrobe,
    showToast,
    refreshData,
    selectedCity,
    setSelectedCity,
    isLiveLocation,
    liveCoordinates,
  } = useApp();
  const currentUser = useCurrentUser();
  const navigate = useNavigate();
  const prefersReducedMotion = useReducedMotion();

  const todayStr = useMemo(() => getLocalDateStr(), []);
  const weekStartStr = useMemo(() => getMondayOfWeekStr(), []);

  // ---------------------------------------------------------------------------
  // SECTION 1 STATE — Today's Outfit (authoritative Weekly Planner source)
  // ---------------------------------------------------------------------------
  const [weeklyPlan, setWeeklyPlan] = useState<WeeklyPlan | null>(null);
  const [todayDay, setTodayDay] = useState<WeeklyPlanDay | null>(null);
  const [loadingToday, setLoadingToday] = useState<boolean>(true);
  const [todayError, setTodayError] = useState<string | null>(null);
  const [isRecordingWear, setIsRecordingWear] = useState<boolean>(false);
  const [isAdjustingWeather, setIsAdjustingWeather] = useState<boolean>(false);
  const [showCityInput, setShowCityInput] = useState<boolean>(false);
  const [cityInput, setCityInput] = useState<string>('');
  const isRecordingWearRef = useRef<boolean>(false);

  const handleAdjustForWeather = async () => {
    if (!weeklyPlan || !todayDay || todayDay.status === 'worn' || isAdjustingWeather) return;
    setIsAdjustingWeather(true);
    try {
      const cityVal = selectedCity?.trim() || currentUser?.location?.trim() || undefined;
      const lat = isLiveLocation && liveCoordinates ? liveCoordinates.latitude : undefined;
      const lon = isLiveLocation && liveCoordinates ? liveCoordinates.longitude : undefined;
      const updatedDay = await api.planner.regenerateDay(weeklyPlan.id, todayDay.id, {
        city: cityVal,
        latitude: lat,
        longitude: lon,
      });
      setTodayDay(updatedDay);
      setWeeklyPlan((prev) =>
        prev
          ? {
              ...prev,
              days: prev.days.map((d) => (d.id === updatedDay.id ? updatedDay : d)),
            }
          : prev
      );
      apiCache.invalidate('planner');
      showToast("Today's outfit updated for the current weather.", 'success');
    } catch {
      showToast("Couldn't adjust today's outfit right now.", 'info');
    } finally {
      setIsAdjustingWeather(false);
    }
  };

  const handleApplyManualCity = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = cityInput.trim();
    if (!trimmed) return;
    setSelectedCity(trimmed);
    setShowCityInput(false);
    await requestWeather({ city: trimmed, force: true });
  };

  const loadTodayFromPlanner = useCallback(async () => {
    if (!currentUser?.id) return;
    setLoadingToday(true);
    setTodayError(null);
    try {
      let plan = await api.planner.getWeeklyPlan(weekStartStr, false, true).catch(() => null);
      if (!plan || !plan.days || plan.days.length === 0) {
        plan = await api.planner.generateWeeklyPlanAsync(weekStartStr, false);
      }
      setWeeklyPlan(plan);
      const match =
        plan?.days?.find((d) => (d.plan_date || '').slice(0, 10) === todayStr) ||
        plan?.days?.[0] ||
        null;
      setTodayDay(match);
    } catch {
      setTodayError("Couldn't load today's outfit. Please try again.");
    } finally {
      setLoadingToday(false);
    }
  }, [currentUser?.id, weekStartStr, todayStr]);

  useEffect(() => {
    loadTodayFromPlanner();
  }, [loadTodayFromPlanner]);

  const handleWearToday = async () => {
    if (!weeklyPlan || !todayDay || todayDay.status === 'worn' || isRecordingWearRef.current) {
      return;
    }
    isRecordingWearRef.current = true;
    setIsRecordingWear(true);
    try {
      const updatedDay = await api.planner.updateDayStatus(weeklyPlan.id, todayDay.id, 'worn');
      if (selectedComplementIds.length > 0) {
        await api.laundry
          .recordWear({
            item_ids: selectedComplementIds,
            date: todayStr,
            source: 'daily_fit',
          })
          .catch(() => {});
      }
      setTodayDay(updatedDay);
      setWeeklyPlan((prev) =>
        prev
          ? {
              ...prev,
              days: prev.days.map((d) => (d.id === updatedDay.id ? updatedDay : d)),
            }
          : prev
      );
      apiCache.invalidate('planner');
      apiCache.invalidate('calendar');
      apiCache.invalidate('wardrobe');
      refreshData();
      showToast("Outfit saved to today's calendar.", 'success');
    } catch {
      showToast("Couldn't record today's outfit. Please try again.", 'info');
    } finally {
      isRecordingWearRef.current = false;
      setIsRecordingWear(false);
    }
  };

  const handleUndoWearToday = async () => {
    if (!weeklyPlan || !todayDay || todayDay.status !== 'worn' || isRecordingWearRef.current) {
      return;
    }
    isRecordingWearRef.current = true;
    setIsRecordingWear(true);
    try {
      const updatedDay = await api.planner.updateDayStatus(weeklyPlan.id, todayDay.id, 'planned');
      setTodayDay(updatedDay);
      setWeeklyPlan((prev) =>
        prev
          ? {
              ...prev,
              days: prev.days.map((d) => (d.id === updatedDay.id ? updatedDay : d)),
            }
          : prev
      );
      apiCache.invalidate('planner');
      apiCache.invalidate('calendar');
      apiCache.invalidate('wardrobe');
      refreshData();
      showToast("Removed from today's worn log.", 'info');
    } catch {
      showToast("Couldn't update wear status. Please try again.", 'info');
    } finally {
      isRecordingWearRef.current = false;
      setIsRecordingWear(false);
    }
  };

  const todayPieces: OutfitPieceItem[] = useMemo(() => {
    const raw = (todayDay?.outfit as any)?.clothing_items || todayDay?.outfit?.pieces || [];
    return raw.map((p: any) => ({
      id: String(p.id),
      name: p.name,
      category: p.category,
      color: p.color,
      brand: p.brand,
      image: p.preferred_image_url || p.image_url || p.image || `/api/v1/clothing/${p.id}/image/original`,
      image_url: p.image_url || p.image || p.preferred_image_url,
      preferredImageUrl: p.preferredImageUrl || p.preferred_image_url,
    }));
  }, [todayDay]);

  // Complementary garments ("Complete the look") from Daily Rotation wardrobe
  const [selectedComplementIds, setSelectedComplementIds] = useState<string[]>([]);
  const complementaryItems = useMemo(() => {
    if (todayPieces.length === 0) return [];
    const coreIds = new Set(todayPieces.map((p) => p.id));
    const isCoolOrRainy =
      weatherStatus === 'available' &&
      ((typeof weather?.temp === 'number' && weather.temp < 21) ||
        (weather?.condition || '').toLowerCase().includes('rain'));
    const picks: { item: typeof wardrobe[number]; reason: string }[] = [];
    for (const item of wardrobe) {
      if (coreIds.has(item.id)) continue;
      if (item.isVaultItem || item.is_vault_item || item.isLuxury || item.is_luxury) continue;
      if (item.laundryStatus === 'in_laundry' || item.laundry_status === 'in_laundry') continue;
      const cat = (item.category || '').toLowerCase();
      if (isCoolOrRainy && /jacket|sweater|cardigan|blazer|coat|hoodie/.test(cat)) {
        if (!picks.some((p) => /jacket|sweater|cardigan|blazer|coat|hoodie/.test((p.item.category || '').toLowerCase()))) {
          picks.push({ item, reason: "Useful for today's cooler weather." });
        }
      } else if (/belt|bag|watch|scarf|tie/.test(cat)) {
        picks.push({ item, reason: 'Complements your outfit.' });
      }
      if (picks.length >= 3) break;
    }
    return picks;
  }, [wardrobe, todayPieces, weatherStatus, weather?.temp, weather?.condition]);

  const toggleComplement = (id: string) => {
    setSelectedComplementIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  // Data-driven occasion availability for Explore an Outfit
  const [occasionOptions, setOccasionOptions] = useState<
    {
      occasion: string;
      label: string;
      status: 'available' | 'limited' | 'insufficient';
      missing_category?: string | null;
      message?: string | null;
    }[]
  >([]);

  useEffect(() => {
    if (!currentUser?.id) return;
    api.recommendations
      .getOccasionAvailability('daily_rotation')
      .then((res) => {
        if (res?.occasions?.length) {
          setOccasionOptions(res.occasions);
          const firstAvail = res.occasions.find((o) => o.status !== 'insufficient');
          if (firstAvail) {
            setExploreOccasion(firstAvail.occasion);
          }
        }
      })
      .catch(() => {});
  }, [currentUser?.id, wardrobe.length]);

  const todayOccasion =
    todayDay?.calendar?.occasion ||
    todayDay?.outfit?.occasion ||
    'Everyday';

  const todayGuidance = useMemo(() => {
    if (todayDay?.explanation_data?.summary) {
      return todayDay.explanation_data.summary;
    }
    const raw = todayDay?.recommendation_explanation;
    if (!raw) return null;
    if (typeof raw === 'string' && raw.trim().startsWith('{')) {
      try {
        const parsed = JSON.parse(raw);
        return typeof parsed?.summary === 'string' ? parsed.summary : null;
      } catch {
        return null;
      }
    }
    return raw;
  }, [todayDay]);

  const isWornToday = todayDay?.status === 'worn';

  // ---------------------------------------------------------------------------
  // SECTION 2 STATE — Explore an Outfit (independent occasion-based state)
  // ---------------------------------------------------------------------------
  const [exploreOccasion, setExploreOccasion] = useState<string>('Casual Outing');
  const [exploreRec, setExploreRec] = useState<Recommendation | null>(null);
  const [exploreLoading, setExploreLoading] = useState<boolean>(false);
  const [exploreError, setExploreError] = useState<string | null>(null);
  const [exploreSaved, setExploreSaved] = useState<boolean>(false);
  const [isSavingExplore, setIsSavingExplore] = useState<boolean>(false);
  const [exploreWorn, setExploreWorn] = useState<boolean>(false);
  const [isWearingExplore, setIsWearingExplore] = useState<boolean>(false);

  const getExploreTrackedIds = useCallback((): string[] => {
    if (!currentUser?.id) return [];
    try {
      const raw = window.localStorage?.getItem(`tailorbird:explore_worn:${currentUser.id}:${exploreOccasion}`);
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed.map(String) : [];
    } catch {
      return [];
    }
  }, [currentUser?.id, exploreOccasion]);

  const recordExploreTrackedIds = useCallback(
    (pieceIds: string[]) => {
      if (!currentUser?.id || pieceIds.length === 0) return;
      try {
        const existing = getExploreTrackedIds();
        const merged = Array.from(new Set([...pieceIds, ...existing])).slice(0, 12);
        window.localStorage?.setItem(
          `tailorbird:explore_worn:${currentUser.id}:${exploreOccasion}`,
          JSON.stringify(merged)
        );
      } catch {
        // ignore storage errors
      }
    },
    [currentUser?.id, exploreOccasion, getExploreTrackedIds]
  );

  const runExploreOutfit = async (forceNew: boolean = false) => {
    if (!currentUser || wardrobe.length === 0 || exploreLoading) return;
    setExploreLoading(true);
    setExploreError(null);
    setExploreSaved(false);
    setExploreWorn(false);

    const cityVal = selectedCity?.trim() || currentUser?.location?.trim() || undefined;
    const lat = isLiveLocation && liveCoordinates ? liveCoordinates.latitude : undefined;
    const lon = isLiveLocation && liveCoordinates ? liveCoordinates.longitude : undefined;
    const currentPieceIds =
      forceNew && exploreRec?.outfit?.pieces
        ? exploreRec.outfit.pieces.map((p) => String(p.id))
        : [];
    const trackedIds = getExploreTrackedIds();
    const excludedIds = Array.from(new Set([...currentPieceIds, ...trackedIds]));

    try {
      let recs = await api.recommendations.generate({
        limit: 1,
        recommendationMode: 'occasion',
        occasion: exploreOccasion,
        city: cityVal,
        latitude: lat,
        longitude: lon,
        forceRegenerate: true,
        wardrobeGroup: 'daily_rotation',
        excludedItemIds: excludedIds.length > 0 ? excludedIds : undefined,
      });
      // If local occasion wear tracking exhausted all combinations, reset local tracking and retry once
      if ((!recs || recs.length === 0 || recs[0]?.status === 'no_items') && trackedIds.length > 0) {
        try {
          window.localStorage?.removeItem(`tailorbird:explore_worn:${currentUser.id}:${exploreOccasion}`);
        } catch {
          // ignore
        }
        recs = await api.recommendations.generate({
          limit: 1,
          recommendationMode: 'occasion',
          occasion: exploreOccasion,
          city: cityVal,
          latitude: lat,
          longitude: lon,
          forceRegenerate: true,
          wardrobeGroup: 'daily_rotation',
          excludedItemIds: currentPieceIds.length > 0 ? currentPieceIds : undefined,
        });
      }
      if (recs && recs.length > 0) {
        setExploreRec(recs[0]);
        setExploreWorn(recs[0]?.wornStatus === 'worn');
      } else {
        setExploreError('No matching outfit found for this occasion in your wardrobe.');
      }
    } catch {
      setExploreError("Couldn't find an outfit right now. Please try again.");
    } finally {
      setExploreLoading(false);
    }
  };

  const handleWearExploreOutfit = async () => {
    if (!exploreRec || exploreWorn || isWearingExplore) return;
    setIsWearingExplore(true);
    try {
      await api.recommendations.markWorn(exploreRec.id);
      setExploreWorn(true);
      const pieceIds = (exploreRec.outfit?.pieces || []).map((p) => String(p.id));
      recordExploreTrackedIds(pieceIds);
      apiCache.invalidate('calendar');
      apiCache.invalidate('wardrobe');
      refreshData();
      showToast("Outfit saved to today's calendar.", 'success');
    } catch {
      showToast("Couldn't record this outfit. Please try again.", 'info');
    } finally {
      setIsWearingExplore(false);
    }
  };

  const handleSaveExploreOutfit = async () => {
    if (!exploreRec || exploreSaved || isSavingExplore) return;
    setIsSavingExplore(true);
    try {
      await api.recommendations.sendFeedback(exploreRec.id, 'save', 'saved_outfit');
      setExploreSaved(true);
      apiCache.invalidate('outfits');
      apiCache.invalidate('saved');
      showToast('Outfit saved to your collection.', 'success');
    } catch {
      showToast("Couldn't save this outfit. Please try again.", 'info');
    } finally {
      setIsSavingExplore(false);
    }
  };

  const explorePieces: OutfitPieceItem[] = useMemo(() => {
    const raw = exploreRec?.outfit?.pieces || [];
    return raw.map((p: any) => ({
      id: String(p.id),
      name: p.name,
      category: p.category,
      color: p.color,
      brand: p.brand,
      image: p.image || p.image_url,
      image_url: p.image_url || p.image,
      preferredImageUrl: p.preferredImageUrl || p.preferred_image_url,
    }));
  }, [exploreRec]);

  // ---------------------------------------------------------------------------
  // RENDER
  // ---------------------------------------------------------------------------
  return (
    <AppShell>
      <div className="max-w-7xl mx-auto pb-16 space-y-6">
        {/* Compact Page Header */}
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3 pb-3 border-b border-[#DDD8CC] dark:border-[#343B36]">
          <div>
            <h1 className="text-3xl sm:text-4xl font-semibold tracking-tight font-sans text-[#232923] dark:text-[#F5F1E8]">
              Daily Fit
            </h1>
            <p className="text-sm text-[#656A63] dark:text-[#A3ABA5] mt-1">
              What you are wearing today, plus a space to explore outfits for any occasion.
            </p>
          </div>
          {/* Weather Status / Enable Location (never defaults to 0°C) */}
          {isWeatherLoading ? (
            <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-[3px] bg-[#EDE7DA] dark:bg-[#262C28] text-xs font-medium text-[#656A63] dark:text-[#A3ABA5] self-start sm:self-auto">
              <SunMedium className="w-3.5 h-3.5 animate-pulse text-[#C96C4B]" />
              <span>Checking weather...</span>
            </div>
          ) : weatherStatus === 'available' && typeof weather?.temp === 'number' ? (
            <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-[3px] bg-[#EDE7DA] dark:bg-[#262C28] text-xs font-medium text-[#232923] dark:text-[#F5F1E8] self-start sm:self-auto">
              <SunMedium className="w-3.5 h-3.5 text-[#C96C4B]" />
              <span>
                {Math.round(weather.temp)}°C
                {weather.condition ? ` · ${weather.condition}` : ''}
                {weather.city ? ` · ${weather.city}` : ''}
              </span>
              <button
                type="button"
                onClick={() => toggleLiveLocation(false)}
                title="Disable location weather"
                className="text-[11px] text-[#656A63] hover:text-[#232923] dark:hover:text-[#F5F1E8] ml-1 cursor-pointer"
              >
                Off
              </button>
            </div>
          ) : weatherStatus === 'provider_unavailable' || weatherStatus === 'location_unavailable' ? (
            <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-[3px] bg-[#EDE7DA] dark:bg-[#262C28] text-xs font-medium text-[#656A63] dark:text-[#A3ABA5] self-start sm:self-auto">
              <span>Weather unavailable</span>
              <button
                type="button"
                onClick={() => requestWeather({ useGps: true, force: true })}
                className="text-[#23483E] dark:text-[#EBD386] underline cursor-pointer"
              >
                Retry
              </button>
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-2 self-start sm:self-auto">
              <button
                type="button"
                onClick={() => requestWeather({ useGps: true, force: true })}
                title="Use local weather to recommend suitable outfits."
                className="inline-flex items-center gap-2 px-3 py-1.5 rounded-[3px] bg-[#EBD386]/70 hover:bg-[#EBD386] dark:bg-[#262C28] text-xs font-medium text-[#232923] dark:text-[#F5F1E8] border border-[#DFC36B] dark:border-[#343B36] transition-colors cursor-pointer"
              >
                <MapPin className="w-3.5 h-3.5 text-[#23483E] dark:text-[#EBD386]" />
                <span>Enable Location</span>
              </button>
              {showCityInput ? (
                <form onSubmit={handleApplyManualCity} className="flex items-center gap-1.5">
                  <input
                    type="text"
                    value={cityInput}
                    onChange={(e) => setCityInput(e.target.value)}
                    placeholder="Enter city..."
                    className="px-2.5 py-1 text-xs rounded-[3px] bg-white dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] text-[#232923] dark:text-[#F5F1E8] w-32 focus:outline-none focus:border-[#23483E]"
                  />
                  <button
                    type="submit"
                    className="px-2.5 py-1 text-xs font-medium rounded-[3px] bg-[#23483E] text-[#F5F1E8] cursor-pointer"
                  >
                    Set
                  </button>
                </form>
              ) : (
                <button
                  type="button"
                  onClick={() => setShowCityInput(true)}
                  className="text-xs text-[#656A63] dark:text-[#A3ABA5] hover:text-[#232923] dark:hover:text-[#F5F1E8] underline cursor-pointer"
                >
                  Enter city
                </button>
              )}
            </div>
          )}
        </div>

        {/* Empty Wardrobe State */}
        {wardrobe.length === 0 ? (
          <div className="rounded-[4px] bg-[#EBD386]/35 dark:bg-[#262C28] border border-[#DDD8CC] dark:border-[#343B36] p-10 text-center max-w-lg mx-auto space-y-4">
            <div className="w-12 h-12 rounded-[3px] bg-[#23483E] text-[#F5F1E8] flex items-center justify-center mx-auto">
              <Shirt className="w-5 h-5" />
            </div>
            <h2 className="text-xl font-semibold text-[#232923] dark:text-[#F5F1E8]">
              Add clothes to see today&apos;s outfit
            </h2>
            <p className="text-sm text-[#656A63] dark:text-[#A3ABA5]">
              Upload your shirts, pants, dresses, or shoes and TailorBird will style your daily and weekly looks.
            </p>
            <Button
              variant="primary"
              size="sm"
              className="bg-[#23483E] text-[#F5F1E8]"
              onClick={() => navigate('/wardrobe')}
            >
              Go to My Wardrobe
            </Button>
          </div>
        ) : (
          /* Two-Section Grid: ~58% Today's Outfit (7 cols) / ~42% Explore an Outfit (5 cols) */
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* ============================================================== */}
            {/* SECTION 1: TODAY'S OUTFIT (Synced with Weekly Planner)          */}
            {/* ============================================================== */}
            <section
              aria-label="Today's Outfit"
              className="lg:col-span-7 rounded-[4px] bg-[#EBD386]/40 dark:bg-[#2A2618] border border-[#DFC36B] dark:border-[#4B4429] p-5 sm:p-7 space-y-6"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <span className="inline-block px-2.5 py-0.5 rounded-[2px] bg-[#23483E] text-[#F5F1E8] text-xs font-medium mb-2">
                    Today&apos;s Outfit
                  </span>
                  <h2 className="text-2xl sm:text-3xl font-semibold text-[#232923] dark:text-[#F5F1E8]">
                    {formatReadableDate(todayStr)}
                  </h2>
                  <p className="text-sm text-[#4A4E47] dark:text-[#D5CEB8] mt-0.5">
                    Planned for <span className="font-semibold">{todayOccasion}</span>
                    {todayDay?.calendar?.event_title ? ` · ${todayDay.calendar.event_title}` : ''}
                  </p>
                </div>

                <button
                  type="button"
                  onClick={() => navigate('/planner')}
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-[#23483E] dark:text-[#EBD386] hover:underline cursor-pointer"
                >
                  <span>Edit in Weekly Planner</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>

              <AnimatePresence mode="wait">
                {loadingToday ? (
                  <motion.div
                    key="today-loading"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    exit={{ opacity: 0 }}
                    className="grid grid-cols-2 sm:grid-cols-3 gap-4"
                  >
                    {[1, 2, 3].map((n) => (
                      <div
                        key={n}
                        className="aspect-[3/4] rounded-[4px] bg-[#F5F1E8]/70 dark:bg-[#1F2421] animate-pulse"
                      />
                    ))}
                  </motion.div>
                ) : todayError ? (
                  <motion.div
                    key="today-error"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    exit={{ opacity: 0 }}
                    className="rounded-[4px] bg-[#F5F1E8] dark:bg-[#1F2421] p-6 text-center space-y-3"
                  >
                    <p className="text-sm text-[#656A63] dark:text-[#A3ABA5]">{todayError}</p>
                    <Button variant="outline" size="sm" onClick={loadTodayFromPlanner}>
                      Try Again
                    </Button>
                  </motion.div>
                ) : todayPieces.length > 0 ? (
                  <motion.div
                    key={todayDay?.id || 'today-outfit'}
                    initial={prefersReducedMotion ? false : { opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={prefersReducedMotion ? undefined : { opacity: 0, y: -6 }}
                    transition={{ duration: 0.25 }}
                    className="space-y-5"
                  >
                    <OutfitComposition
                      pieces={todayPieces}
                      onPieceClick={(piece) => navigate(`/wardrobe/${piece.id}`)}
                    />

                    {todayGuidance && (
                      <p className="text-sm text-[#232923] dark:text-[#F5F1E8] bg-[#F5F1E8]/75 dark:bg-[#1F2421]/80 rounded-[3px] px-4 py-3 border border-[#DDD8CC]/80 dark:border-[#343B36]">
                        {todayGuidance}
                      </p>
                    )}

                    {/* Weather-Aware Styling Banner & Essentials (driven by DailyWeatherProfile) */}
                    {weatherStatus === 'available' && typeof weather?.temp === 'number' && (() => {
                      const wp = weather.weatherProfile || (weather as any).weather_profile;
                      const cond = (weather.condition || '').toLowerCase();
                      const rainProb = wp?.max_rain_probability ?? weather.rainProbability ?? 0;
                      const umbrellaAction = wp?.umbrella_action ?? (/rain|drizzle|storm|shower/.test(cond) || rainProb >= 50 ? 'recommended' : 'none');
                      const rainwearAction = wp?.rainwear_action ?? 'none';
                      const sunglassesAction = wp?.sunglasses_action ?? (/sun|clear/.test(cond) && (weather.uvIndex ?? 0) >= 6 ? 'recommended' : 'none');
                      const needsLayer = Boolean(wp?.needs_removable_layer ?? (weather.temp < 19));
                      const isRain = umbrellaAction === 'recommended' || rainwearAction === 'recommended';
                      const isCloudy = !isRain && /cloud|overcast|fog|mist/.test(cond);
                      const isSunny = !isRain && !isCloudy && (sunglassesAction !== 'none' || /sun|clear/.test(cond));
                      const profileNote = wp?.explanations?.[0];

                      return (
                        <div className="rounded-[3px] bg-[#F5F1E8]/90 dark:bg-[#1F2421] px-4 py-3 border border-[#DDD8CC] dark:border-[#343B36] space-y-2.5">
                          <div className="flex flex-wrap items-center justify-between gap-3">
                            <div className="flex items-center gap-2.5 text-xs text-[#232923] dark:text-[#F5F1E8]">
                              {isRain ? (
                                <CloudRain className="w-4 h-4 text-[#23483E] dark:text-[#A3B8CE] shrink-0" />
                              ) : isCloudy ? (
                                <Cloud className="w-4 h-4 text-[#656A63] dark:text-[#A3B8CE] shrink-0" />
                              ) : (
                                <SunMedium className="w-4 h-4 text-[#C96C4B] shrink-0" />
                              )}
                              <span>
                                <span className="font-semibold">
                                  {Math.round(weather.temp)}°C
                                  {typeof weather.lowTemp === 'number' && typeof weather.highTemp === 'number' && weather.highTemp > weather.lowTemp
                                    ? ` (${Math.round(weather.lowTemp)}–${Math.round(weather.highTemp)}°C)`
                                    : ''}
                                  {weather.condition ? ` · ${weather.condition}` : ''}
                                </span>
                                {' — '}
                                {profileNote
                                  ? profileNote
                                  : isRain
                                    ? 'Rain is expected during active hours — bring rain protection.'
                                    : isCloudy
                                      ? 'Cloudy skies with low rain risk — no umbrella needed.'
                                      : isSunny
                                        ? 'Sunny conditions — breathable fabrics fit well.'
                                        : needsLayer
                                          ? 'Cooler temperatures — a removable layer is useful.'
                                          : 'Comfortable all-day weather for your planned look.'}
                              </span>
                            </div>
                            {!isWornToday && (
                              <button
                                type="button"
                                disabled={isAdjustingWeather}
                                onClick={handleAdjustForWeather}
                                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-[2px] bg-[#23483E] hover:bg-[#1A362E] text-[#F5F1E8] text-xs font-medium transition-colors cursor-pointer shrink-0"
                              >
                                <RefreshCw className={cn('w-3 h-3', isAdjustingWeather && 'animate-spin')} />
                                <span>{isAdjustingWeather ? 'Adjusting...' : "Adjust for today's weather"}</span>
                              </button>
                            )}
                          </div>

                          {(umbrellaAction === 'recommended' || rainwearAction === 'recommended' || sunglassesAction === 'recommended') && (
                            <div className="flex flex-wrap items-center gap-2">
                              {umbrellaAction === 'recommended' && (
                                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-[2px] bg-[#A3B8CE]/35 text-[#232923] dark:text-[#F5F1E8] text-[11px] font-medium">
                                  <Umbrella className="w-3.5 h-3.5 text-[#23483E] dark:text-[#EBD386]" />
                                  Carry an Umbrella
                                </span>
                              )}
                              {rainwearAction === 'recommended' && (
                                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-[2px] bg-[#A3B8CE]/35 text-[#232923] dark:text-[#F5F1E8] text-[11px] font-medium">
                                  <CloudRain className="w-3.5 h-3.5 text-[#23483E] dark:text-[#EBD386]" />
                                  Wear a Raincoat
                                </span>
                              )}
                              {sunglassesAction === 'recommended' && (
                                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-[2px] bg-[#EBD386]/65 text-[#232923] text-[11px] font-medium">
                                  <Glasses className="w-3.5 h-3.5 text-[#C96C4B]" />
                                  Wear Sunglasses
                                </span>
                              )}
                            </div>
                          )}
                        </div>
                      );
                    })()}

                    {/* Complete the look (complementary wardrobe items) */}
                    {complementaryItems.length > 0 && (
                      <div className="pt-2 space-y-2.5">
                        <p className="text-xs font-semibold text-[#232923] dark:text-[#F5F1E8]">
                          Complete the look
                        </p>
                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                          {complementaryItems.map(({ item, reason }) => {
                            const selected = selectedComplementIds.includes(item.id);
                            const catLabel = getGarmentCategoryLabel(item.category);
                            return (
                              <button
                                key={item.id}
                                type="button"
                                disabled={isWornToday}
                                onClick={() => toggleComplement(item.id)}
                                className={cn(
                                  'flex items-center gap-2.5 p-2 rounded-[3px] border text-left transition-colors cursor-pointer',
                                  selected
                                    ? 'bg-[#23483E] text-[#F5F1E8] border-[#23483E]'
                                    : 'bg-[#F5F1E8]/85 dark:bg-[#1F2421] text-[#232923] dark:text-[#F5F1E8] border-[#DDD8CC] dark:border-[#343B36] hover:border-[#23483E]'
                                )}
                              >
                                <img
                                  src={resolveImageUrl(item.image)}
                                  alt={catLabel}
                                  className="w-10 h-12 rounded-[2px] object-cover shrink-0 bg-[#EDE7DA]"
                                  onError={(e) => {
                                    (e.currentTarget as HTMLImageElement).src = FALLBACK_POST_IMAGE;
                                  }}
                                />
                                <div className="min-w-0 flex-1">
                                  <p className="text-xs font-semibold truncate">{catLabel}</p>
                                  <p className={cn('text-[11px] line-clamp-2', selected ? 'text-[#DCE7E2]' : 'text-[#656A63] dark:text-[#A3ABA5]')}>
                                    {reason}
                                  </p>
                                </div>
                                <span className="shrink-0">
                                  {selected ? <Check className="w-3.5 h-3.5" /> : <Plus className="w-3.5 h-3.5 opacity-60" />}
                                </span>
                              </button>
                            );
                          })}
                        </div>
                      </div>
                    )}

                    {/* Primary Action: Wear This Outfit / Worn Today */}
                    <div className="flex flex-wrap items-center gap-3 pt-1">
                      {isWornToday ? (
                        <>
                          <div className="inline-flex items-center gap-2 px-5 py-2.5 rounded-[3px] bg-[#23483E] text-[#F5F1E8] text-sm font-semibold">
                            <Check className="w-4 h-4" />
                            <span>Worn Today</span>
                          </div>
                          <button
                            type="button"
                            disabled={isRecordingWear}
                            onClick={handleUndoWearToday}
                            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-[3px] text-xs font-medium text-[#656A63] dark:text-[#A3ABA5] hover:text-[#232923] dark:hover:text-[#F5F1E8] cursor-pointer"
                          >
                            <RotateCcw className="w-3.5 h-3.5" />
                            <span>Undo</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => navigate('/calendar')}
                            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-[3px] text-xs font-medium text-[#23483E] dark:text-[#EBD386] hover:underline cursor-pointer ml-auto"
                          >
                            <CalendarIcon className="w-3.5 h-3.5" />
                            <span>View in Calendar</span>
                          </button>
                        </>
                      ) : (
                        <Button
                          variant="primary"
                          size="md"
                          disabled={isRecordingWear}
                          onClick={handleWearToday}
                          className="bg-[#23483E] hover:bg-[#1A362E] text-[#F5F1E8] font-semibold px-6"
                          icon={<Check className="w-4 h-4" />}
                        >
                          {isRecordingWear ? 'Saving...' : 'Wear This Outfit'}
                        </Button>
                      )}
                    </div>
                  </motion.div>
                ) : (
                  <motion.div
                    key="today-empty"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    className="rounded-[4px] bg-[#F5F1E8] dark:bg-[#1F2421] p-6 text-center space-y-3"
                  >
                    <p className="text-sm text-[#656A63] dark:text-[#A3ABA5]">
                      No outfit planned for today yet.
                    </p>
                    <Button variant="primary" size="sm" onClick={() => navigate('/planner')}>
                      Open Weekly Planner
                    </Button>
                  </motion.div>
                )}
              </AnimatePresence>
            </section>

            {/* ============================================================== */}
            {/* SECTION 2: EXPLORE AN OUTFIT (Independent Occasion Explorer)   */}
            {/* ============================================================== */}
            <section
              aria-label="Explore an Outfit"
              className="lg:col-span-5 rounded-[4px] bg-[#A3B8CE]/25 dark:bg-[#1E252D] border border-[#8FA8C2]/55 dark:border-[#343B36] p-5 sm:p-6 space-y-5"
            >
              <div>
                <span className="inline-block px-2.5 py-0.5 rounded-[2px] bg-[#C96C4B] text-[#F5F1E8] text-xs font-medium mb-2">
                  Explore an Outfit
                </span>
                <h2 className="text-xl sm:text-2xl font-semibold text-[#232923] dark:text-[#F5F1E8]">
                  Style for another occasion
                </h2>
                <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] mt-1">
                  Try combinations from your wardrobe without changing today&apos;s plan.
                </p>
              </div>

              {/* Data-driven Occasion Selector Pills */}
              <div className="space-y-2">
                <div className="flex flex-wrap gap-2">
                  {(occasionOptions.length > 0
                    ? occasionOptions.filter((o) => o.status !== 'insufficient')
                    : EXPLORE_OCCASIONS.map((o) => ({ occasion: o.value, label: o.label, status: 'available' as const }))
                  ).map((occ) => {
                    const active = exploreOccasion === occ.occasion;
                    return (
                      <button
                        key={occ.occasion}
                        type="button"
                        onClick={() => setExploreOccasion(occ.occasion)}
                        className={cn(
                          'px-3 py-1.5 min-h-[36px] rounded-[3px] text-xs font-medium transition-colors cursor-pointer border',
                          active
                            ? 'bg-[#23483E] text-[#F5F1E8] border-[#23483E]'
                            : 'bg-[#F5F1E8] dark:bg-[#171A18] text-[#232923] dark:text-[#F5F1E8] border-[#DDD8CC] dark:border-[#343B36] hover:border-[#23483E]'
                        )}
                      >
                        {occ.label}
                      </button>
                    );
                  })}
                </div>
                {occasionOptions.length > 0 &&
                  occasionOptions.every((o) => o.status === 'insufficient') && (
                    <p className="text-xs text-[#656A63] dark:text-[#A3ABA5]">
                      {occasionOptions[0]?.message || 'Add a top, bottom, and footwear in Daily Rotation to explore outfits.'}
                    </p>
                  )}
              </div>

              {/* Primary Action: Find an Outfit */}
              <div className="flex items-center gap-2">
                <Button
                  variant="primary"
                  size="sm"
                  disabled={exploreLoading}
                  onClick={() => runExploreOutfit(false)}
                  className="bg-[#23483E] hover:bg-[#1A362E] text-[#F5F1E8] font-semibold flex-1"
                  icon={<Sparkles className={cn('w-4 h-4', exploreLoading && 'animate-spin')} />}
                >
                  {exploreLoading ? 'Finding an outfit...' : 'Find an Outfit'}
                </Button>
                {exploreRec && (
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={exploreLoading}
                    onClick={() => runExploreOutfit(true)}
                    icon={<RefreshCw className="w-3.5 h-3.5" />}
                  >
                    Try Another
                  </Button>
                )}
              </div>

              {/* Exploratory Outfit Result */}
              <AnimatePresence mode="wait">
                {exploreLoading ? (
                  <motion.div
                    key="explore-loading"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    exit={{ opacity: 0 }}
                    className="grid grid-cols-2 gap-3 pt-2"
                  >
                    {[1, 2].map((n) => (
                      <div
                        key={n}
                        className="aspect-[3/4] rounded-[4px] bg-[#F5F1E8]/70 dark:bg-[#1F2421] animate-pulse"
                      />
                    ))}
                  </motion.div>
                ) : exploreError ? (
                  <motion.div
                    key="explore-error"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    className="rounded-[4px] bg-[#F5F1E8] dark:bg-[#1F2421] p-4 text-xs text-[#656A63] dark:text-[#A3ABA5]"
                  >
                    {exploreError}
                  </motion.div>
                ) : exploreRec && explorePieces.length > 0 ? (
                  <motion.div
                    key={exploreRec.id}
                    initial={prefersReducedMotion ? false : { opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={prefersReducedMotion ? undefined : { opacity: 0, y: -6 }}
                    transition={{ duration: 0.25 }}
                    className="space-y-4 pt-1"
                  >
                    <OutfitComposition
                      pieces={explorePieces}
                      compact
                      onPieceClick={(piece) => navigate(`/wardrobe/${piece.id}`)}
                    />

                    {(typeof exploreRec.reasoning === 'string' ? exploreRec.reasoning : exploreRec.reasons?.[0]) && (
                      <p className="text-xs text-[#232923] dark:text-[#F5F1E8] bg-[#F5F1E8]/80 dark:bg-[#1F2421]/80 rounded-[3px] px-3.5 py-2.5 border border-[#DDD8CC]/80 dark:border-[#343B36] leading-relaxed">
                        {typeof exploreRec.reasoning === 'string' ? exploreRec.reasoning : exploreRec.reasons?.[0]}
                      </p>
                    )}

                    <div className="flex flex-wrap items-center gap-2">
                      <Button
                        variant="primary"
                        size="sm"
                        disabled={exploreWorn || isWearingExplore}
                        onClick={handleWearExploreOutfit}
                        className="flex-1 bg-[#23483E] hover:bg-[#1A362E] text-[#F5F1E8]"
                        icon={<Check className="w-3.5 h-3.5" />}
                      >
                        {exploreWorn ? 'Worn Today' : isWearingExplore ? 'Saving...' : 'Wear This Outfit'}
                      </Button>
                      <Button
                        variant={exploreSaved ? 'outline' : 'primary'}
                        size="sm"
                        disabled={exploreSaved || isSavingExplore}
                        onClick={handleSaveExploreOutfit}
                        className={cn(
                          'flex-1',
                          exploreSaved
                            ? 'border-[#23483E] text-[#23483E] dark:text-[#EBD386]'
                            : 'bg-[#79566E] hover:bg-[#65465B] text-[#F5F1E8]'
                        )}
                        icon={<Bookmark className="w-3.5 h-3.5" />}
                      >
                        {exploreSaved ? 'Saved' : isSavingExplore ? 'Saving...' : 'Save Outfit'}
                      </Button>
                    </div>
                  </motion.div>
                ) : exploreRec?.status === 'no_items' ? (
                  <motion.div
                    key="explore-no-items"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    className="rounded-[4px] bg-[#F5F1E8] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] p-5 text-center space-y-2"
                  >
                    <p className="text-xs font-medium text-[#232923] dark:text-[#F5F1E8]">
                      No suitable outfit available for this occasion.
                    </p>
                    {exploreRec.empty_reason?.message && (
                      <p className="text-xs text-[#656A63] dark:text-[#A3ABA5]">
                        {exploreRec.empty_reason.message}
                      </p>
                    )}
                  </motion.div>
                ) : (
                  <motion.div
                    key="explore-idle"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    className="rounded-[4px] bg-[#F5F1E8]/65 dark:bg-[#1F2421]/60 border border-dashed border-[#8FA8C2] dark:border-[#343B36] p-6 text-center"
                  >
                    <p className="text-xs text-[#656A63] dark:text-[#A3ABA5]">
                      Choose an occasion above and click <span className="font-semibold text-[#232923] dark:text-[#F5F1E8]">Find an Outfit</span> to explore looks.
                    </p>
                  </motion.div>
                )}
              </AnimatePresence>
            </section>
          </div>
        )}
      </div>
    </AppShell>
  );
};
