import React, { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import {
  Calendar as CalendarIcon,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  CheckCircle,
  Check,
  Clock,
  Sun,
  Shirt,
  AlertCircle,
  Palette,
  ExternalLink,
  Plus,
  X,
  Layers,
  MapPin,
  Tag,
  ArrowRight,
  CheckCircle2,
  Trash2,
  RotateCcw,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { WardrobeLoader } from '../components/ui/LuxuryPageLoader';
import { Button } from '../components/ui/Button';
import { Modal } from '../components/ui/Modal';
import { useApp } from '../context/AppContext';
import { sortOutfitPieces } from '../utils/outfitOrder';
import { formatGarmentName } from '../utils/garmentName';
import { OutfitComposition } from '../components/outfit/OutfitComposition';
import { api } from '../services/api';
import {
  WeeklyPlan,
  WeeklyPlanDay,
  WeeklyDayStatus,
  Outfit,
  ClothingItem,
  CalendarEvent,
} from '../types';
import { FALLBACK_POST_IMAGE } from '../utils/imageUrl';
import { cn } from '../utils/cn';
import { useSignedMediaUrl } from '../utils/mediaDelivery';

function PlannerImage({ src, alt, className }: { src?: string | null; alt: string; className?: string }) {
  const image = useSignedMediaUrl(src, FALLBACK_POST_IMAGE);
  return <img src={image.src} alt={alt} className={className} loading="lazy" decoding="async" onError={image.handleImageError} />;
}


export const WeeklyPlanner: React.FC = () => {
  const { wardrobe, showToast } = useApp();

  // Calculate current week Monday
  const getMonday = (d: Date): string => {
    const date = new Date(d);
    const day = date.getDay();
    const diff = date.getDate() - day + (day === 0 ? -6 : 1);
    const monday = new Date(date.setDate(diff));
    return monday.toISOString().split('T')[0];
  };

  const todayStr = useMemo(() => new Date().toISOString().split('T')[0], []);
  const [currentWeekStart, setCurrentWeekStart] = useState<string>(() => getMonday(new Date()));

  const [plan, setPlan] = useState<WeeklyPlan | null>(null);
  const [calendarEvents, setCalendarEvents] = useState<CalendarEvent[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [generating, setGenerating] = useState<boolean>(false);
  const [planError, setPlanError] = useState<string | null>(null);
  const [selectedDayDate, setSelectedDayDate] = useState<string>(todayStr);
  const [isDayCardOpen, setIsDayCardOpen] = useState<boolean>(false);
  const [hoveredDayDate, setHoveredDayDate] = useState<string | null>(null);
  const [lockedDayDate, setLockedDayDate] = useState<string | null>(null);
  const hoverTimerRef = useRef<number | null>(null);

  const scheduleHoverOpen = useCallback((planDate: string) => {
    if (hoverTimerRef.current) window.clearTimeout(hoverTimerRef.current);
    hoverTimerRef.current = window.setTimeout(() => {
      setHoveredDayDate(planDate);
    }, 120);
  }, []);

  const scheduleHoverClose = useCallback(() => {
    if (hoverTimerRef.current) window.clearTimeout(hoverTimerRef.current);
    hoverTimerRef.current = window.setTimeout(() => {
      setHoveredDayDate(null);
    }, 140);
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setIsDayCardOpen(false);
        setHoveredDayDate(null);
        setLockedDayDate(null);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      if (hoverTimerRef.current) window.clearTimeout(hoverTimerRef.current);
    };
  }, []);

  const generatingRef = useRef<boolean>(false);
  const pollAbortRef = useRef<AbortController | null>(null);

  const [regeneratingDayId, setRegeneratingDayId] = useState<string | null>(null);
  const [actionDayId, setActionDayId] = useState<string | null>(null);

  // Manual outfit selection modal state
  const [changeOutfitModalDay, setChangeOutfitModalDay] = useState<WeeklyPlanDay | null>(null);
  const [selectedTopId, setSelectedTopId] = useState<string>('');
  const [selectedBottomId, setSelectedBottomId] = useState<string>('');
  const [selectedShoesId, setSelectedShoesId] = useState<string>('');

  // Abort in-flight job polling on unmount
  useEffect(() => {
    return () => {
      pollAbortRef.current?.abort();
    };
  }, []);

  // Load weekly plan and events (with page-refresh active job recovery & explicit error states)
  const loadWeekData = useCallback(async (weekStart: string) => {
    pollAbortRef.current?.abort();
    const controller = new AbortController();
    pollAbortRef.current = controller;

    setLoading(true);
    setPlanError(null);
    try {
      const endD = new Date(weekStart);
      endD.setDate(endD.getDate() + 6);
      const weekEnd = endD.toISOString().split('T')[0];

      const [existingPlanData, eventsData] = await Promise.all([
        api.planner.getWeeklyPlan(weekStart, false).catch(() => null),
        api.calendar.listEvents(weekStart, weekEnd).catch(() => []),
      ]);
      if (controller.signal.aborted) return;

      setCalendarEvents(eventsData || []);
      let planData = existingPlanData;

      // Check for an active in-progress job saved across page refresh
      const storageKey = `tailorbird:weekly_job:${weekStart}`;
      let savedJob: { jobId?: string; startedAt?: number; forceRegenerate?: boolean } | null = null;
      try {
        const raw = window.sessionStorage?.getItem(storageKey);
        if (raw) {
          const parsed = JSON.parse(raw);
          if (parsed?.jobId && parsed?.startedAt && Date.now() - parsed.startedAt < 180_000) {
            savedJob = parsed;
          } else {
            window.sessionStorage?.removeItem(storageKey);
          }
        }
      } catch {
        savedJob = null;
      }

      if (savedJob?.jobId) {
        if (planData && planData.days && planData.days.length > 0 && !savedJob.forceRegenerate) {
          try {
            window.sessionStorage?.removeItem(storageKey);
          } catch {
            // Ignore
          }
        } else {
          if (planData) setPlan(planData);
          setGenerating(true);
          generatingRef.current = true;
          try {
            planData = await api.planner.pollWeeklyJob(savedJob.jobId, weekStart, { signal: controller.signal });
          } catch (pollErr: any) {
            if (pollErr?.name === 'AbortError') return;
            const errMsg = pollErr?.message || 'Weekly outfit generation failed. Please retry.';
            setPlanError(errMsg);
          } finally {
            generatingRef.current = false;
            setGenerating(false);
          }
        }
      } else if (!planData || !planData.days || planData.days.length === 0) {
        // Not in DB weekly table yet -> generate asynchronously via worker & persist to DB
        setGenerating(true);
        generatingRef.current = true;
        try {
          planData = await api.planner.generateWeeklyPlanAsync(weekStart, false, { signal: controller.signal });
        } catch (genErr: any) {
          if (genErr?.name === 'AbortError') return;
          const errMsg = genErr?.message || 'Could not generate your 7-day plan. Please retry.';
          setPlanError(errMsg);
          showToast(errMsg, 'error');
        } finally {
          generatingRef.current = false;
          setGenerating(false);
        }
      }

      if (controller.signal.aborted) return;
      if (planData && planData.days && planData.days.length > 0) {
        setPlan(planData);
        setPlanError(null);
      } else if (!savedJob?.jobId) {
        setPlan((prev) => (prev && prev.week_start_date === weekStart ? prev : null));
      }

      // If selected day is outside this week, select the first day or today if in range
      const inRange = todayStr >= weekStart && todayStr <= weekEnd;
      setSelectedDayDate(inRange ? todayStr : weekStart);
    } catch (err: any) {
      if (err?.name === 'AbortError') return;
      console.error('Failed to load weekly planner:', err);
      const errMsg = err?.message || 'Could not load weekly schedule.';
      setPlanError(errMsg);
      showToast(errMsg, 'error');
    } finally {
      if (!controller.signal.aborted) {
        setLoading(false);
      }
    }
  }, [todayStr, showToast]);

  useEffect(() => {
    loadWeekData(currentWeekStart);
  }, [currentWeekStart, loadWeekData]);

  // Navigate weeks
  const shiftWeek = (offsetWeeks: number) => {
    const current = new Date(currentWeekStart + 'T00:00:00');
    current.setDate(current.getDate() + offsetWeeks * 7);
    setCurrentWeekStart(current.toISOString().split('T')[0]);
  };

  const jumpToToday = () => {
    const currentMon = getMonday(new Date());
    setCurrentWeekStart(currentMon);
    setSelectedDayDate(todayStr);
  };

  const formatWeekRange = (startStr: string) => {
    try {
      const start = new Date(startStr + 'T00:00:00');
      const end = new Date(start);
      end.setDate(end.getDate() + 6);
      const opt: Intl.DateTimeFormatOptions = { month: 'short', day: 'numeric' };
      return `${start.toLocaleDateString(undefined, opt)} – ${end.toLocaleDateString(undefined, { ...opt, year: 'numeric' })}`;
    } catch {
      return startStr;
    }
  };

  // Generate / Regenerate Week (deduplicated against duplicate submissions, preserves prior plan on failure)
  const handleGeneratePlan = async (force: boolean = false) => {
    if (generatingRef.current) return;
    pollAbortRef.current?.abort();
    const controller = new AbortController();
    pollAbortRef.current = controller;

    generatingRef.current = true;
    setGenerating(true);
    setPlanError(null);
    try {
      const data = await api.planner.generateWeeklyPlanAsync(currentWeekStart, force, { signal: controller.signal });
      if (controller.signal.aborted) return;
      setPlan(data);
      setPlanError(null);
      showToast(force ? 'Weekly schedule regenerated!' : '7-day ensemble plan ready!', 'success');
    } catch (err: any) {
      if (err?.name === 'AbortError') return;
      console.error('Error generating weekly plan:', err);
      const errMsg = err?.message || 'Failed to generate weekly plan';
      setPlanError(errMsg);
      showToast(errMsg, 'error');
    } finally {
      generatingRef.current = false;
      if (!controller.signal.aborted) {
        setGenerating(false);
      }
    }
  };

  // Regenerate single day look
  const handleRegenerateDay = async (dayId: string) => {
    if (!plan) return;
    setRegeneratingDayId(dayId);
    try {
      const updatedDay = await api.planner.regenerateDay(plan.id, dayId);
      setPlan((prev) => {
        if (!prev) return prev;
        return {
          ...prev,
          days: prev.days.map((d) => (d.id === dayId ? updatedDay : d)),
        };
      });
      showToast('Ensemble refreshed for this day!', 'success');
    } catch (err: any) {
      showToast(err?.message || 'Could not regenerate day look', 'error');
    } finally {
      setRegeneratingDayId(null);
    }
  };

  // Explicit status change (e.g. Wear This Outfit)
  const handleUpdateStatus = async (dayId: string, newStatus: WeeklyDayStatus) => {
    if (!plan) return;
    setActionDayId(dayId);
    try {
      const updatedDay = await api.planner.updateDayStatus(plan.id, dayId, newStatus);
      setPlan((prev) => {
        if (!prev) return prev;
        return {
          ...prev,
          days: prev.days.map((d) => (d.id === dayId ? updatedDay : d)),
        };
      });
      if (newStatus === 'worn') {
        showToast('Ensemble logged as worn. Wear tracking updated.', 'success');
      } else if (newStatus === 'accepted') {
        showToast('Ensemble confirmed for this day.', 'success');
      } else if (newStatus === 'planned') {
        showToast('Wear log undone. Day reset to planned.', 'info');
      }
    } catch (err: any) {
      showToast(err?.message || 'Could not update status', 'error');
    } finally {
      setActionDayId(null);
    }
  };

  // Manual Outfit Selection Save
  const handleSaveManualOutfit = async () => {
    if (!plan || !changeOutfitModalDay) return;
    const clothingIds = [selectedTopId, selectedBottomId, selectedShoesId].filter(Boolean);
    if (clothingIds.length === 0) {
      showToast('Please select at least one garment from your wardrobe', 'error');
      return;
    }
    setActionDayId(changeOutfitModalDay.id);
    try {
      const updatedDay = await api.planner.updateDayOutfit(plan.id, changeOutfitModalDay.id, {
        clothingItemIds: clothingIds,
      });
      setPlan((prev) => {
        if (!prev) return prev;
        return {
          ...prev,
          days: prev.days.map((d) => (d.id === changeOutfitModalDay.id ? updatedDay : d)),
        };
      });
      setChangeOutfitModalDay(null);
      setSelectedTopId('');
      setSelectedBottomId('');
      setSelectedShoesId('');
      showToast('Custom look assigned to day!', 'success');
    } catch (err: any) {
      showToast(err?.message || 'Could not update outfit', 'error');
    } finally {
      setActionDayId(null);
    }
  };

  // Open outfit picker modal
  const openOutfitPicker = (day: WeeklyPlanDay) => {
    setChangeOutfitModalDay(day);
    const existingIds = day.outfit?.clothing_items?.map((i) => i.id) || [];
    // Pre-populate if existing
    const tops = wardrobe.filter((w) => ['top', 'shirt', 't_shirt', 'sweater', 'blazer', 'kurta'].some((c) => (w.category || '').toLowerCase().includes(c)));
    const bottoms = wardrobe.filter((w) => ['bottom', 'pant', 'jean', 'trouser', 'skirt', 'shorts'].some((c) => (w.category || '').toLowerCase().includes(c)));
    const shoes = wardrobe.filter((w) => ['shoe', 'footwear', 'sneaker', 'loafer'].some((c) => (w.category || '').toLowerCase().includes(c)));

    const curTop = tops.find((t) => existingIds.includes(t.id));
    const curBot = bottoms.find((b) => existingIds.includes(b.id));
    const curSho = shoes.find((s) => existingIds.includes(s.id));

    setSelectedTopId(curTop?.id || (tops[0]?.id || ''));
    setSelectedBottomId(curBot?.id || (bottoms[0]?.id || ''));
    setSelectedShoesId(curSho?.id || (shoes[0]?.id || ''));
  };

  // Find currently selected day object
  const selectedDayObj: WeeklyPlanDay | undefined = useMemo(() => {
    return plan?.days.find((d) => d.plan_date === selectedDayDate);
  }, [plan, selectedDayDate]);

  // Calendar events matching the selected day
  const selectedDayEvents = useMemo(() => {
    return calendarEvents.filter((e) => e.event_date === selectedDayDate);
  }, [calendarEvents, selectedDayDate]);

  // Wardrobe items grouped for picker modal
  const wardrobeTops = useMemo(() => wardrobe.filter((i) => !i.reviewRequired && ['top', 'shirt', 't_shirt', 'sweater', 'blazer', 'kurta', 'dress'].some((k) => (i.category || '').toLowerCase().includes(k))), [wardrobe]);
  const wardrobeBottoms = useMemo(() => wardrobe.filter((i) => !i.reviewRequired && ['bottom', 'pant', 'jean', 'trouser', 'skirt', 'shorts'].some((k) => (i.category || '').toLowerCase().includes(k))), [wardrobe]);
  const wardrobeShoes = useMemo(() => wardrobe.filter((i) => !i.reviewRequired && ['shoe', 'footwear', 'sneaker', 'loafer', 'boot'].some((k) => (i.category || '').toLowerCase().includes(k))), [wardrobe]);

  return (
    <AppShell wide>
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-10 select-none">
        {/* Workspace Header */}
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-6 pb-6 border-b border-[#DDD8CC] dark:border-[#343B36]">
          <div className="space-y-1.5">
            <h1 className="text-3xl sm:text-4xl font-sans font-extrabold text-[#232923] dark:text-[#F5F1E8] tracking-tight">
              Weekly <span className="text-[#23483E] dark:text-[#79A896]">Planner</span>
            </h1>
            <p className="text-xs sm:text-sm text-[#656A63] dark:text-[#A3ABA5] max-w-xl font-sans leading-relaxed">
              Seven days planned together with calendar events, local weather, and fresh daily tops.
            </p>
          </div>

          {/* Navigation Controls & Action Buttons */}
          <div className="flex items-center gap-3 flex-wrap">
            {/* Week navigation strip */}
            <div className="flex items-center bg-white dark:bg-[#171A18] rounded-[2px] p-1 border border-[#DDD8CC] dark:border-[#343B36] shadow-2xs">
              <button
                onClick={() => shiftWeek(-1)}
                className="p-2 rounded-[2px] hover:bg-[#EFEAE0] dark:hover:bg-[#1F2421] text-[#232923] dark:text-[#F5F1E8] transition-colors cursor-pointer"
                title="Previous Week"
                aria-label="Previous week"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>

              <span className="px-3.5 text-xs font-sans font-semibold text-[#232923] dark:text-[#F5F1E8] min-w-[140px] text-center">
                {formatWeekRange(currentWeekStart)}
              </span>

              <button
                onClick={() => shiftWeek(1)}
                className="p-2 rounded-[2px] hover:bg-[#EFEAE0] dark:hover:bg-[#1F2421] text-[#232923] dark:text-[#F5F1E8] transition-colors cursor-pointer"
                title="Next Week"
                aria-label="Next week"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>

            {/* Today shortcut */}
            <button
              onClick={jumpToToday}
              className="px-3.5 py-2.5 rounded-[2px] bg-white dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] text-xs font-sans font-semibold uppercase tracking-[0.14em] text-[#232923] dark:text-[#F5F1E8] hover:border-[#23483E] dark:hover:border-[#79A896] transition-colors cursor-pointer shadow-2xs"
            >
              Today
            </button>

            {/* Generate / Regenerate Week CTA */}
            <Button
              onClick={() => handleGeneratePlan(plan !== null)}
              isLoading={generating}
              variant="primary"
              className="rounded-[2px] bg-[#232923] hover:bg-[#23483E] dark:bg-[#F5F1E8] dark:text-[#232923] dark:hover:bg-[#FFFFFF] text-white uppercase tracking-[0.16em] text-xs font-semibold px-5 py-2.5 shadow-sm"
            >
              {generating ? (
                <span>Composing...</span>
              ) : plan ? (
                <span className="flex items-center gap-1.5">
                  <RefreshCw className="w-3.5 h-3.5" />
                  <span>Regenerate Week</span>
                </span>
              ) : (
                <span className="flex items-center gap-1.5">
                  <CalendarDays className="w-3.5 h-3.5" />
                  <span>Generate Week Plan</span>
                </span>
              )}
            </Button>
          </div>
        </div>

        {/* ----------------------------------------------------------- */}
        {/* MAIN BODY: 7-DAY OVERVIEW + SELECTED DAY DETAIL PANEL       */}
        {/* ----------------------------------------------------------- */}
        {planError && !loading && (
          <div
            role="alert"
            className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-4 rounded-[2px] bg-[#FDF2F2] dark:bg-[#2A181D] border border-[#E5B8B8] dark:border-[#6B3340] text-[#23483E] dark:text-[#F2C6CC]"
          >
            <div className="flex items-start gap-3">
              <AlertCircle className="w-5 h-5 mt-0.5 shrink-0" />
              <div className="space-y-0.5">
                <p className="text-xs font-sans font-bold uppercase tracking-[0.14em]">
                  Weekly Plan Generation Notice
                </p>
                <p className="text-xs sm:text-sm font-sans">{planError}</p>
              </div>
            </div>
            <Button
              onClick={() => handleGeneratePlan(plan !== null)}
              isLoading={generating}
              variant="secondary"
              className="shrink-0 rounded-[2px] border border-[#23483E]/40 text-xs font-semibold uppercase tracking-[0.12em] px-4 py-2"
            >
              Retry
            </Button>
          </div>
        )}

        {loading ? (
          <WardrobeLoader
            title="Planning Your 7-Day Outfits"
            subtitle="Checking calendar events, weather, and unique shirt rotation."
          />
        ) : !plan || plan.days.length === 0 ? (
          /* Empty Week Plan State */
          <div className="bg-white dark:bg-[#171A18] rounded-[2px] p-12 sm:p-16 border border-[#DDD8CC] dark:border-[#343B36] text-center max-w-xl mx-auto shadow-xs space-y-6">
            <div className="w-16 h-16 rounded-[2px] bg-[#EFEAE0] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] flex items-center justify-center mx-auto text-[#23483E] dark:text-[#79A896]">
              {planError ? <AlertCircle className="w-8 h-8" /> : <CalendarIcon className="w-8 h-8" />}
            </div>
            <div className="space-y-2">
              <h3 className="text-2xl font-sans font-bold text-[#232923] dark:text-[#F5F1E8]">
                {planError
                  ? 'Could Not Build Week Plan'
                  : `No Outfits Planned for ${formatWeekRange(currentWeekStart)}`}
              </h3>
              <p className="text-xs sm:text-sm text-[#656A63] dark:text-[#A3ABA5] max-w-sm mx-auto leading-relaxed font-sans">
                {planError
                  ? planError
                  : 'Create a 7-day plan matched to your calendar events, weather forecast, and wardrobe.'}
              </p>
            </div>
            <Button
              onClick={() => handleGeneratePlan(false)}
              isLoading={generating}
              variant="primary"
              className="rounded-[2px] bg-[#232923] hover:bg-[#23483E] dark:bg-[#F5F1E8] dark:text-[#232923] text-white uppercase tracking-[0.16em] text-xs font-semibold px-8 py-3"
            >
              <CalendarDays className="w-4 h-4 mr-2" />
              {planError ? 'Retry Generation' : 'Generate 7-Day Looks'}
            </Button>
          </div>
        ) : (
          <div className="space-y-4">
            {/* ======================================================= */}
            {/* DESKTOP: FULL-WIDTH 7-PANEL ACCORDION WARDROBE          */}
            {/* ======================================================= */}
            {(() => {
              const activeAccordionDate = lockedDayDate || hoveredDayDate;
              const hasActive = Boolean(activeAccordionDate);
              const panelPalettes = [
                'bg-[#EBD386] dark:bg-[#2F2B1D]', // Mon: butter yellow
                'bg-[#A3B8CE] dark:bg-[#1F2730]', // Tue: dusty blue
                'bg-[#E3B29D] dark:bg-[#2E221D]', // Wed: soft peach
                'bg-[#DCE7E2] dark:bg-[#1D2925]', // Thu: pale sage
                'bg-[#E6D8E2] dark:bg-[#2A2028]', // Fri: muted plum
                'bg-[#EDE4D0] dark:bg-[#2A261E]', // Sat: warm sand
                'bg-[#C8DFDC] dark:bg-[#1B2B29]', // Sun: soft teal
              ];

              return (
                <div
                  onMouseLeave={scheduleHoverClose}
                  className="hidden lg:flex items-stretch gap-1.5 w-full h-[calc(100vh-14rem)] min-h-[520px] max-h-[680px]"
                >
                  {plan.days.map((day, dayIdx) => {
                    const bgClass = panelPalettes[dayIdx % panelPalettes.length];
                    const dObj = new Date(day.plan_date + 'T00:00:00');
                    const weekdayShort = dObj.toLocaleDateString(undefined, { weekday: 'short' });
                    const weekdayLong = dObj.toLocaleDateString(undefined, { weekday: 'long' });
                    const dateNum = dObj.getDate();
                    const dateShort = dObj.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
                    const isToday = day.plan_date === todayStr;
                    const isActive = activeAccordionDate === day.plan_date;
                    const isShrunk = hasActive && !isActive;

                    const exp = day.explanation_data || {};
                    const context = exp.context || {};
                    const outfit = day.outfit;
                    const items = sortOutfitPieces(outfit?.clothing_items || []);
                    const sWeather =
                      typeof context.weather === 'string'
                        ? context.weather
                        : context.temperature !== undefined
                          ? `${Math.round(Number(context.temperature))}°C`
                          : null;
                    const sWhy =
                      exp.summary ||
                      (Array.isArray(exp.reasons) && exp.reasons.length > 0 ? exp.reasons[0] : null) ||
                      outfit?.description ||
                      null;

                    return (
                      <div
                        key={day.id}
                        role="button"
                        tabIndex={0}
                        aria-expanded={isActive}
                        onMouseEnter={() => scheduleHoverOpen(day.plan_date)}
                        onFocus={() => setHoveredDayDate(day.plan_date)}
                        onClick={() => {
                          setSelectedDayDate(day.plan_date);
                          setLockedDayDate((prev) => (prev === day.plan_date ? null : day.plan_date));
                        }}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            setSelectedDayDate(day.plan_date);
                            setLockedDayDate((prev) => (prev === day.plan_date ? null : day.plan_date));
                          }
                        }}
                        style={{
                          flexGrow: isActive ? 8.5 : isShrunk ? 0.65 : 1,
                          flexBasis: 0,
                          transition: 'flex-grow 520ms cubic-bezier(0.22, 1, 0.36, 1)',
                        }}
                        className={cn(
                          'min-w-0 rounded-[4px] border overflow-hidden flex flex-col cursor-pointer select-none relative text-left focus:outline-none',
                          bgClass,
                          isActive
                            ? 'border-[#23483E] dark:border-[#79A896] shadow-soft-lg'
                            : isToday
                              ? 'border-[#23483E]/70 dark:border-[#79A896]/70'
                              : 'border-[#DDD8CC]/80 dark:border-[#343B36]'
                        )}
                      >
                        {/* Compact Day Strip Header */}
                        <div className="px-3 py-2.5 border-b border-[#232923]/10 dark:border-white/10 flex items-center justify-between gap-2 shrink-0">
                          <div className="min-w-0">
                            <span className="text-xs font-semibold text-[#23483E] dark:text-[#79A896] block truncate">
                              {isActive ? weekdayLong : weekdayShort}
                            </span>
                            <span className="text-xs font-medium text-[#232923] dark:text-[#F5F1E8] block truncate">
                              {isShrunk ? dateNum : dateShort}
                            </span>
                          </div>
                          {!isShrunk && (
                            <div className="flex items-center gap-1.5 shrink-0">
                              {day.status === 'worn' && (
                                <span className="px-2 py-0.5 rounded-[2px] bg-[#23483E] text-[#F5F1E8] text-[10px] font-medium">
                                  Worn
                                </span>
                              )}
                              {lockedDayDate === day.plan_date && (
                                <button
                                  type="button"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    setLockedDayDate(null);
                                  }}
                                  aria-label="Collapse day"
                                  className="p-1 rounded-[2px] bg-white/60 dark:bg-black/30 text-[#232923] dark:text-[#F5F1E8] hover:bg-white cursor-pointer"
                                >
                                  <X className="w-3.5 h-3.5" />
                                </button>
                              )}
                            </div>
                          )}
                        </div>

                        {/* Shrunk Inactive Strip */}
                        {isShrunk ? (
                          <div className="flex-1 flex flex-col items-center justify-center p-2 opacity-75">
                            <span className="[writing-mode:vertical-rl] rotate-180 text-xs font-medium text-[#232923]/80 dark:text-[#F5F1E8]/80 tracking-wide truncate max-h-40">
                              {outfit?.name || context.occasion || exp.occasion || weekdayShort}
                            </span>
                          </div>
                        ) : isActive ? (
                          /* Expanded Active Panel Spread */
                          <div className="flex-1 p-5 grid grid-cols-12 gap-5 overflow-hidden animate-fade-in">
                            <div className="col-span-7 grid grid-cols-3 gap-3 items-stretch">
                              {items.length > 0 ? (
                                items.slice(0, 4).map((item) => {
                                  const cleanName = formatGarmentName(item.name, item.category);
                                  return (
                                    <div
                                      key={item.id}
                                      className="flex flex-col rounded-[4px] bg-[#F5F1E8]/90 dark:bg-[#171A18]/85 border border-[#232923]/10 dark:border-white/10 overflow-hidden p-2"
                                    >
                                      <div className="flex-1 min-h-0 flex items-center justify-center overflow-hidden">
                                        <PlannerImage
                                          src={item.preferred_image_url || item.image_url}
                                          alt={cleanName}
                                          className="w-full h-full object-contain transition-transform duration-300 hover:scale-[1.04]"
                                        />
                                      </div>
                                      <p className="pt-2 text-xs font-medium text-[#232923] dark:text-[#F5F1E8] text-center truncate">
                                        {cleanName}
                                      </p>
                                    </div>
                                  );
                                })
                              ) : (
                                <div className="col-span-3 flex flex-col items-center justify-center rounded-[4px] border border-dashed border-[#232923]/25 p-6 text-center">
                                  <Shirt className="w-7 h-7 mb-2 opacity-50" />
                                  <p className="text-sm font-medium text-[#232923] dark:text-[#F5F1E8]">
                                    No outfit assigned
                                  </p>
                                </div>
                              )}
                            </div>

                            <div className="col-span-5 flex flex-col justify-between bg-[#F5F1E8]/85 dark:bg-[#171A18]/85 rounded-[4px] p-4 border border-[#232923]/10 dark:border-white/10 overflow-y-auto">
                              <div className="space-y-3">
                                <div>
                                  <span className="text-xs font-medium text-[#23483E] dark:text-[#79A896]">
                                    {context.occasion || exp.occasion || 'Daily Look'}
                                  </span>
                                  <h3 className="text-xl font-sans font-semibold text-[#232923] dark:text-[#F5F1E8] mt-0.5">
                                    {outfit?.name || 'Planned Outfit'}
                                  </h3>
                                  {sWeather && (
                                    <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] mt-1">
                                      Forecast: {sWeather}
                                    </p>
                                  )}
                                </div>

                                {sWhy && (
                                  <p className="text-sm text-[#232923]/85 dark:text-[#F5F1E8]/85 leading-relaxed">
                                    {sWhy}
                                  </p>
                                )}
                              </div>

                              <div
                                className="pt-4 flex flex-wrap gap-2"
                                onClick={(e) => e.stopPropagation()}
                              >
                                {day.status !== 'worn' && outfit && (
                                  <Button
                                    variant="primary"
                                    size="sm"
                                    disabled={actionDayId === day.id}
                                    onClick={() => handleUpdateStatus(day.id, 'worn')}
                                    icon={<Check className="w-3.5 h-3.5" />}
                                  >
                                    Mark Worn
                                  </Button>
                                )}
                                <Button
                                  variant="outline"
                                  size="sm"
                                  disabled={regeneratingDayId === day.id}
                                  onClick={() => handleRegenerateDay(day.id)}
                                  icon={<RefreshCw className={cn('w-3.5 h-3.5', regeneratingDayId === day.id && 'animate-spin')} />}
                                >
                                  Regenerate
                                </Button>
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  onClick={() => {
                                    setSelectedDayDate(day.plan_date);
                                    setIsDayCardOpen(true);
                                  }}
                                >
                                  More Details
                                </Button>
                              </div>
                            </div>
                          </div>
                        ) : (
                          /* Default Equal-Width Vertical Strip */
                          <div className="flex-1 p-2.5 flex flex-col justify-between gap-2 overflow-hidden">
                            {items.length > 0 ? (
                              <div className="flex-1 grid grid-rows-3 gap-2 min-h-0">
                                {items.slice(0, 3).map((item) => {
                                  const cleanName = formatGarmentName(item.name, item.category);
                                  return (
                                    <div
                                      key={item.id}
                                      className="rounded-[3px] bg-[#F5F1E8]/85 dark:bg-[#171A18]/80 p-1.5 flex flex-col items-center justify-between min-h-0 overflow-hidden"
                                    >
                                      <div className="flex-1 w-full min-h-0 flex items-center justify-center overflow-hidden">
                                        <PlannerImage
                                          src={item.preferred_image_url || item.image_url}
                                          alt={cleanName}
                                          className="w-full h-full object-contain"
                                        />
                                      </div>
                                      <span className="text-[11px] font-medium text-[#232923] dark:text-[#F5F1E8] truncate w-full text-center pt-1">
                                        {cleanName}
                                      </span>
                                    </div>
                                  );
                                })}
                              </div>
                            ) : (
                              <div className="flex-1 rounded-[3px] border border-dashed border-[#232923]/20 flex flex-col items-center justify-center text-center p-2">
                                <Shirt className="w-5 h-5 mb-1 opacity-40" />
                                <span className="text-xs text-[#656A63]">Unassigned</span>
                              </div>
                            )}

                            <p className="text-[11px] font-medium text-[#232923]/80 dark:text-[#F5F1E8]/80 truncate text-center">
                              {context.occasion || exp.occasion || 'Daily'}
                            </p>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              );
            })()}

            {/* ======================================================= */}
            {/* MOBILE: COMPACT 7-DAY SELECTOR + FULL-WIDTH DAY OUTFIT  */}
            {/* ======================================================= */}
            <div className="lg:hidden space-y-4">
              <div className="grid grid-cols-7 gap-1.5">
                {plan.days.map((day, idx) => {
                  const dObj = new Date(day.plan_date + 'T00:00:00');
                  const weekdayShort = dObj.toLocaleDateString(undefined, { weekday: 'short' });
                  const dateNum = dObj.getDate();
                  const active = selectedDayDate === day.plan_date;
                  const tints = [
                    'bg-[#EBD386]',
                    'bg-[#A3B8CE]',
                    'bg-[#E3B29D]',
                    'bg-[#DCE7E2]',
                    'bg-[#E6D8E2]',
                    'bg-[#EDE4D0]',
                    'bg-[#C8DFDC]',
                  ];
                  return (
                    <button
                      key={day.id}
                      type="button"
                      onClick={() => setSelectedDayDate(day.plan_date)}
                      className={cn(
                        'py-2 px-1 min-h-[52px] rounded-[3px] border flex flex-col items-center justify-center transition-colors cursor-pointer',
                        active
                          ? 'bg-[#23483E] text-[#F5F1E8] border-[#23483E]'
                          : cn(tints[idx % tints.length], 'text-[#232923] border-[#DDD8CC]')
                      )}
                    >
                      <span className="text-[10px] font-semibold">{weekdayShort}</span>
                      <span className="text-xs font-bold mt-0.5">{dateNum}</span>
                    </button>
                  );
                })}
              </div>

              {(() => {
                const mobileDay = plan.days.find((d) => d.plan_date === selectedDayDate) || plan.days[0];
                if (!mobileDay) return null;
                const mExp = mobileDay.explanation_data || {};
                const mCtx = mExp.context || {};
                const mOutfit = mobileDay.outfit;
                const mPieces = mOutfit?.clothing_items || [];
                return (
                  <div
                    key={mobileDay.id}
                    className="rounded-[4px] bg-[#F5F1E8] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] p-4 space-y-4 animate-fade-in"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div>
                        <p className="text-xs font-medium text-[#23483E] dark:text-[#79A896]">
                          {mCtx.occasion || mExp.occasion || 'Planned Outfit'}
                        </p>
                        <h3 className="text-lg font-sans font-semibold text-[#232923] dark:text-[#F5F1E8]">
                          {mOutfit?.name || 'Daily Look'}
                        </h3>
                      </div>
                      {mobileDay.status === 'worn' && (
                        <span className="px-2.5 py-0.5 rounded-[2px] bg-[#23483E] text-[#F5F1E8] text-xs font-medium">
                          Worn
                        </span>
                      )}
                    </div>

                    {mPieces.length > 0 && <OutfitComposition pieces={mPieces as any} />}

                    <div className="flex flex-wrap gap-2 pt-2">
                      {mobileDay.status !== 'worn' && mOutfit && (
                        <Button
                          variant="primary"
                          size="sm"
                          disabled={actionDayId === mobileDay.id}
                          onClick={() => handleUpdateStatus(mobileDay.id, 'worn')}
                          icon={<Check className="w-3.5 h-3.5" />}
                        >
                          Mark Worn
                        </Button>
                      )}
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={regeneratingDayId === mobileDay.id}
                        onClick={() => handleRegenerateDay(mobileDay.id)}
                        icon={<RefreshCw className={cn('w-3.5 h-3.5', regeneratingDayId === mobileDay.id && 'animate-spin')} />}
                      >
                        Regenerate
                      </Button>
                      <Button variant="ghost" size="sm" onClick={() => setIsDayCardOpen(true)}>
                        Details
                      </Button>
                    </div>
                  </div>
                );
              })()}
            </div>

            {/* ------------------------------------------------------- */}
            {/* FLOATING HOVER-ON-CLICK CLOTH RECOMMENDATION OVERLAY    */}
            {/* ------------------------------------------------------- */}
            {isDayCardOpen && selectedDayObj && (
              <div
                className="fixed inset-0 z-50 bg-[#232923]/45 dark:bg-black/65 backdrop-blur-xs flex items-center justify-center p-4 sm:p-6 animate-fadeIn"
                onClick={() => setIsDayCardOpen(false)}
              >
                <div
                  className="bg-white dark:bg-[#171A18] rounded-[4px] border border-[#DDD8CC] dark:border-[#343B36] w-full max-w-4xl max-h-[90vh] overflow-y-auto p-6 sm:p-8 space-y-6 shadow-soft-xl relative"
                  onClick={(e) => e.stopPropagation()}
                >
                  <button
                    onClick={() => setIsDayCardOpen(false)}
                    aria-label="Close day recommendation"
                    className="absolute top-4 right-4 p-2 rounded-[2px] border border-[#DDD8CC] dark:border-[#343B36] text-[#656A63] hover:text-[#232923] dark:hover:text-[#F5F1E8] hover:border-[#23483E] transition-colors cursor-pointer"
                  >
                    <X className="w-4 h-4" />
                  </button>
                {/* Panel Header */}
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-6 border-b border-[#DDD8CC] dark:border-[#343B36]">
                  <div>
                    <div className="flex items-center gap-2 mb-1">
                      <span className="text-[10px] font-sans font-bold uppercase tracking-[0.2em] text-[#23483E] dark:text-[#79A896]">
                        Selected Day Blueprint
                      </span>
                      {selectedDayObj.plan_date === todayStr && (
                        <span className="px-2 py-0.5 rounded-[1px] bg-[#23483E] text-white text-[9px] font-sans font-bold uppercase">
                          Today
                        </span>
                      )}
                    </div>
                    <h2 className="text-2xl sm:text-3xl font-serif text-[#232923] dark:text-[#F5F1E8]">
                      {new Date(selectedDayObj.plan_date + 'T00:00:00').toLocaleDateString(undefined, {
                        weekday: 'long',
                        month: 'long',
                        day: 'numeric',
                        year: 'numeric',
                      })}
                    </h2>
                  </div>

                  {/* Actions for this specific day */}
                  <div className="flex items-center gap-2.5 flex-wrap">
                    {/* Wear This Outfit action */}
                    {selectedDayObj.outfit && selectedDayObj.status !== 'worn' && (
                      <button
                        onClick={() => handleUpdateStatus(selectedDayObj.id, 'worn')}
                        disabled={actionDayId === selectedDayObj.id}
                        className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-[2px] bg-[#232923] hover:bg-[#23483E] dark:bg-[#F5F1E8] dark:text-[#232923] text-white text-xs font-sans font-semibold uppercase tracking-[0.14em] transition-colors cursor-pointer shadow-xs"
                      >
                        <Check className="w-3.5 h-3.5" />
                        <span>Wear This Outfit</span>
                      </button>
                    )}

                    {selectedDayObj.status === 'worn' && (
                      <div className="inline-flex items-center gap-2">
                        <span className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-[2px] bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300 text-xs font-sans font-bold uppercase tracking-[0.12em]">
                          <CheckCircle2 className="w-4 h-4" />
                          <span>Ensemble Worn</span>
                        </span>
                        <button
                          onClick={() => handleUpdateStatus(selectedDayObj.id, 'planned')}
                          disabled={actionDayId === selectedDayObj.id}
                          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-[2px] border border-[#DDD8CC] dark:border-[#343B36] hover:border-[#23483E] text-xs font-sans font-semibold uppercase tracking-[0.12em] text-[#23483E] dark:text-[#79A896] transition-colors cursor-pointer"
                          title="Undo Worn"
                        >
                          <RotateCcw className="w-3.5 h-3.5" />
                          <span>Undo Wore</span>
                        </button>
                      </div>
                    )}

                    {/* Change / Customize Outfit */}
                    <button
                      onClick={() => openOutfitPicker(selectedDayObj)}
                      className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-[2px] border border-[#DDD8CC] dark:border-[#343B36] text-xs font-sans font-semibold uppercase tracking-[0.14em] text-[#232923] dark:text-[#F5F1E8] hover:border-[#23483E] dark:hover:border-[#79A896] transition-colors cursor-pointer"
                    >
                      <Shirt className="w-3.5 h-3.5" />
                      <span>Change Outfit</span>
                    </button>

                    {/* Regenerate AI look */}
                    <button
                      onClick={() => handleRegenerateDay(selectedDayObj.id)}
                      disabled={regeneratingDayId === selectedDayObj.id}
                      className="p-2.5 rounded-[2px] border border-[#DDD8CC] dark:border-[#343B36] text-[#232923] dark:text-[#F5F1E8] hover:border-[#23483E] dark:hover:border-[#79A896] transition-colors cursor-pointer"
                      title="Regenerate this day with AI"
                      aria-label="Regenerate look"
                    >
                      <RefreshCw className={cn('w-4 h-4', regeneratingDayId === selectedDayObj.id && 'animate-spin text-[#23483E]')} />
                    </button>
                  </div>
                </div>

                {/* Day Details: Left Column (Events & Rationale), Right Column (Garment Pieces) */}
                <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
                  {/* Left Column: Context, Events & Styling Explanation */}
                  <div className="lg:col-span-5 space-y-6">
                    {/* Calendar Events Section */}
                    <div className="space-y-3">
                      <div className="flex items-center gap-2 text-xs font-sans font-bold uppercase tracking-[0.16em] text-[#656A63] dark:text-[#A3ABA5]">
                        <CalendarIcon className="w-3.5 h-3.5" />
                        <span>Scheduled Events ({selectedDayEvents.length})</span>
                      </div>

                      {selectedDayEvents.length === 0 ? (
                        <div className="p-3.5 rounded-[2px] bg-[#EFEAE0] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] text-xs text-[#656A63] dark:text-[#A3ABA5] font-sans">
                          No calendar events scheduled for this day. Styled for flexible everyday wear.
                        </div>
                      ) : (
                        <div className="space-y-2">
                          {selectedDayEvents.map((evt) => (
                            <div
                              key={evt.id}
                              className="p-3.5 rounded-[2px] bg-[#EFEAE0] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] flex items-start justify-between gap-3 text-xs"
                            >
                              <div>
                                <p className="font-semibold text-[#232923] dark:text-[#F5F1E8]">
                                  {evt.display_title}
                                </p>
                                <p className="text-[11px] text-[#656A63] dark:text-[#A3ABA5] mt-0.5">
                                  {evt.is_all_day ? 'All Day' : evt.start_time ? `${evt.start_time.slice(0, 5)} - ${evt.end_time?.slice(0, 5) || ''}` : 'Scheduled'}
                                </p>
                              </div>
                              {evt.occasion && (
                                <span className="text-[10px] font-sans px-2 py-0.5 rounded-[1px] bg-white dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] text-[#23483E] dark:text-[#79A896]">
                                  {evt.occasion}
                                </span>
                              )}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>

                    {/* Styling Notes */}
                    <div className="space-y-3">
                      <div className="flex items-center gap-2 text-xs font-sans font-bold uppercase tracking-[0.14em] text-[#656A63] dark:text-[#A3ABA5]">
                        <Shirt className="w-3.5 h-3.5 text-[#23483E] dark:text-[#79A896]" />
                        <span>Why This Outfit Fits</span>
                      </div>

                      <div className="p-4 rounded-[2px] bg-[#EFEAE0] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] space-y-2 text-xs font-sans">
                        <p className="font-semibold text-[#232923] dark:text-[#F5F1E8]">
                          {selectedDayObj.explanation_data?.summary || 'Daily Outfit'}
                        </p>
                        {selectedDayObj.explanation_data?.reasons?.map((reason, i) => (
                          <div key={i} className="flex items-start gap-2 text-[#656A63] dark:text-[#A3ABA5] text-xs">
                            <span className="text-[#23483E] dark:text-[#79A896] font-bold">•</span>
                            <span>{reason}</span>
                          </div>
                        ))}
                        {selectedDayObj.explanation_data?.wardrobe_limitation && (
                          <div className="mt-2 pt-2 border-t border-[#DDD8CC] dark:border-[#343B36] text-[11px] text-amber-800 dark:text-amber-300">
                            {selectedDayObj.explanation_data.wardrobe_limitation}
                          </div>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Right Column: Garment Pieces Cards Grid */}
                  <div className="lg:col-span-7 space-y-4">
                    <div className="flex items-center justify-between text-xs font-sans font-bold uppercase tracking-[0.16em] text-[#656A63] dark:text-[#A3ABA5]">
                      <span>Ensemble Pieces ({selectedDayObj.outfit?.clothing_items?.length || 0})</span>
                      <span>Verified Wardrobe Items</span>
                    </div>

                    {!selectedDayObj.outfit || !selectedDayObj.outfit.clothing_items || selectedDayObj.outfit.clothing_items.length === 0 ? (
                      <div className="p-8 text-center rounded-[2px] border border-dashed border-[#DDD8CC] dark:border-[#343B36] space-y-3">
                        <AlertCircle className="w-8 h-8 mx-auto text-[#23483E] opacity-70" />
                        <p className="text-xs font-semibold text-[#232923] dark:text-[#F5F1E8] font-sans">
                          {selectedDayObj.explanation_data?.status === 'WARDROBE_GAP'
                            ? `Wardrobe Gap (${selectedDayObj.explanation_data?.requested_occasion || 'Selected Occasion'})`
                            : 'No ensemble assigned to this date yet.'}
                        </p>
                        <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] font-sans max-w-md mx-auto">
                          {selectedDayObj.explanation_data?.reason || selectedDayObj.explanation_data?.summary || 'Select garments manually or add items to your wardrobe for this occasion.'}
                        </p>
                        {Array.isArray(selectedDayObj.explanation_data?.suggested_additions) && selectedDayObj.explanation_data.suggested_additions.length > 0 && (
                          <p className="text-[11px] text-[#23483E] dark:text-[#79A896] font-sans">
                            Suggested additions: {selectedDayObj.explanation_data.suggested_additions.join(', ')}
                          </p>
                        )}
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => openOutfitPicker(selectedDayObj)}
                          className="text-xs uppercase tracking-[0.12em]"
                        >
                          Select Clothes
                        </Button>
                      </div>
                    ) : (
                      <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-4">
                        {selectedDayObj.outfit.clothing_items.map((item) => {
                          const reusedIds = new Set(
                            (selectedDayObj.explanation_data?.reused_garments || []).map((g: any) => String(g.id))
                          );
                          const isReusedPiece = reusedIds.has(String(item.id));
                          return (
                            <div
                              key={item.id}
                              className="bg-[#EFEAE0] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] rounded-[2px] overflow-hidden group shadow-2xs"
                            >
                              <div className="aspect-[4/5] bg-white dark:bg-[#171A18] overflow-hidden relative">
                                <PlannerImage
                                  src={item.preferred_image_url || item.image_url}
                                  alt={item.name}
                                  className="w-full h-full object-cover transition-transform duration-300 group-hover:scale-105"
                                />
                                {isReusedPiece && (
                                  <span className="absolute top-2 left-2 bg-amber-900/85 text-amber-100 font-sans text-[9px] uppercase tracking-wider px-1.5 py-0.5 rounded-[1px]">
                                    Reused
                                  </span>
                                )}
                              </div>
                              <div className="p-3.5 space-y-1">
                                <p className="text-xs font-serif font-bold text-[#232923] dark:text-[#F5F1E8] truncate">
                                  {item.name}
                                </p>
                                <div className="flex items-center justify-between text-[11px] text-[#656A63] dark:text-[#A3ABA5] font-sans">
                                  <span>{item.category}</span>
                                  <span>{item.color}</span>
                                </div>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                </div>
              </div>
              </div>
            )}
          </div>
        )}

        {/* ----------------------------------------------------------- */}
        {/* MANUAL OUTFIT PICKER MODAL                                  */}
        {/* ----------------------------------------------------------- */}
        {changeOutfitModalDay && (
          <Modal
            isOpen={true}
            onClose={() => setChangeOutfitModalDay(null)}
            title="Customize Day Look"
          >
            <div className="space-y-6 select-none max-h-[75vh] overflow-y-auto px-1">
              <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] font-sans">
                Choose garments from your verified wardrobe to assign to{' '}
                <span className="font-semibold text-[#232923] dark:text-[#F5F1E8]">
                  {new Date(changeOutfitModalDay.plan_date + 'T00:00:00').toLocaleDateString(undefined, {
                    weekday: 'long',
                    month: 'short',
                    day: 'numeric',
                  })}
                </span>
                .
              </p>

              {/* Top Piece Selection */}
              <div className="space-y-2">
                <label className="text-xs font-sans font-bold uppercase tracking-[0.14em] text-[#232923] dark:text-[#F5F1E8] block">
                  1. Select Top Piece
                </label>
                <div className="grid grid-cols-3 sm:grid-cols-4 gap-2.5 max-h-48 overflow-y-auto p-1 border border-[#DDD8CC] dark:border-[#343B36] rounded-[2px]">
                  {wardrobeTops.map((top) => (
                    <div
                      key={top.id}
                      onClick={() => setSelectedTopId(top.id)}
                      className={cn(
                        'aspect-[3/4] rounded-[2px] overflow-hidden border cursor-pointer relative',
                        selectedTopId === top.id
                          ? 'border-[#23483E] ring-2 ring-[#23483E]'
                          : 'border-[#DDD8CC] dark:border-[#343B36] opacity-75 hover:opacity-100'
                      )}
                    >
                      <PlannerImage
                        src={top.preferredImageUrl || top.imageUrl}
                        alt={top.name}
                        className="w-full h-full object-cover"
                      />
                      {selectedTopId === top.id && (
                        <span className="absolute top-1 right-1 bg-[#23483E] text-white text-[9px] px-1 rounded-full">
                          ✓
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              {/* Bottom Piece Selection */}
              <div className="space-y-2">
                <label className="text-xs font-sans font-bold uppercase tracking-[0.14em] text-[#232923] dark:text-[#F5F1E8] block">
                  2. Select Bottom Piece
                </label>
                <div className="grid grid-cols-3 sm:grid-cols-4 gap-2.5 max-h-48 overflow-y-auto p-1 border border-[#DDD8CC] dark:border-[#343B36] rounded-[2px]">
                  {wardrobeBottoms.map((bot) => (
                    <div
                      key={bot.id}
                      onClick={() => setSelectedBottomId(bot.id)}
                      className={cn(
                        'aspect-[3/4] rounded-[2px] overflow-hidden border cursor-pointer relative',
                        selectedBottomId === bot.id
                          ? 'border-[#23483E] ring-2 ring-[#23483E]'
                          : 'border-[#DDD8CC] dark:border-[#343B36] opacity-75 hover:opacity-100'
                      )}
                    >
                      <PlannerImage
                        src={bot.preferredImageUrl || bot.imageUrl}
                        alt={bot.name}
                        className="w-full h-full object-cover"
                      />
                      {selectedBottomId === bot.id && (
                        <span className="absolute top-1 right-1 bg-[#23483E] text-white text-[9px] px-1 rounded-full">
                          ✓
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              {/* Shoes Selection */}
              <div className="space-y-2">
                <label className="text-xs font-sans font-bold uppercase tracking-[0.14em] text-[#232923] dark:text-[#F5F1E8] block">
                  3. Select Footwear
                </label>
                <div className="grid grid-cols-3 sm:grid-cols-4 gap-2.5 max-h-48 overflow-y-auto p-1 border border-[#DDD8CC] dark:border-[#343B36] rounded-[2px]">
                  {wardrobeShoes.map((sho) => (
                    <div
                      key={sho.id}
                      onClick={() => setSelectedShoesId(sho.id)}
                      className={cn(
                        'aspect-[3/4] rounded-[2px] overflow-hidden border cursor-pointer relative',
                        selectedShoesId === sho.id
                          ? 'border-[#23483E] ring-2 ring-[#23483E]'
                          : 'border-[#DDD8CC] dark:border-[#343B36] opacity-75 hover:opacity-100'
                      )}
                    >
                      <PlannerImage
                        src={sho.preferredImageUrl || sho.imageUrl}
                        alt={sho.name}
                        className="w-full h-full object-cover"
                      />
                      {selectedShoesId === sho.id && (
                        <span className="absolute top-1 right-1 bg-[#23483E] text-white text-[9px] px-1 rounded-full">
                          ✓
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              {/* Modal Actions */}
              <div className="pt-4 border-t border-[#DDD8CC] dark:border-[#343B36] flex items-center justify-end gap-3">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setChangeOutfitModalDay(null)}
                  className="text-xs uppercase tracking-[0.12em]"
                >
                  Cancel
                </Button>
                <Button
                  variant="primary"
                  size="sm"
                  onClick={handleSaveManualOutfit}
                  isLoading={actionDayId === changeOutfitModalDay.id}
                  className="text-xs uppercase tracking-[0.14em] bg-[#232923] hover:bg-[#23483E] text-white"
                >
                  Assign Look
                </Button>
              </div>
            </div>
          </Modal>
        )}
      </div>
    </AppShell>
  );
};
