import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  SunMedium,
  CloudSun,
  Shirt,
  RefreshCw,
  Check,
  Bookmark,
  ArrowRight,
  ArrowLeftRight,
  RotateCcw,
  AlertCircle,
  Navigation,
} from 'lucide-react';
import { Recommendation, Weather } from '../../types';
import { useApp } from '../../context/AppContext';
import { Button } from '../ui/Button';
import { WardrobeLoader } from '../ui/LuxuryPageLoader';
import { WeatherCard } from '../ui/WeatherCard';
import { resolveImageUrl, FALLBACK_POST_IMAGE } from '../../utils/imageUrl';
import { api } from '../../services/api';
import { DailySuggestionsSections } from './DailySuggestionsSections';

interface DailyEditRecommendationProps {
  dailyFit: Recommendation | null;
  dailyFitError?: string | null;
  weather: Weather | null;
  activeOccasion: string;
  isGenerating: boolean;
  wardrobeCount: number;
  onRegenerate: () => Promise<void>;
  onRetry?: () => Promise<any>;
  onWear: () => Promise<void>;
  onUndoWear?: () => Promise<void>;
  showToast: (message: string, type: 'success' | 'error' | 'info') => void;
}

export const DailyEditRecommendation: React.FC<DailyEditRecommendationProps> = ({
  dailyFit,
  dailyFitError,
  weather,
  activeOccasion,
  isGenerating,
  wardrobeCount,
  onRegenerate,
  onRetry,
  onWear,
  onUndoWear,
  showToast,
}) => {
  const navigate = useNavigate();
  const { weatherStatus, toggleLiveLocation } = useApp();
  const [isRecordingWear, setIsRecordingWear] = useState(false);
  const [isSaved, setIsSaved] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [showMobileWeather, setShowMobileWeather] = useState(false);

  const outfit = dailyFit?.outfit;
  const pieces = outfit?.pieces || [];
  const isWorn = dailyFit?.wornStatus === 'worn';

  // Handle Wear Action
  const handleWear = async () => {
    if (!dailyFit || isRecordingWear || isWorn) return;
    setIsRecordingWear(true);
    try {
      await onWear();
      import('canvas-confetti')
        .then((mod) => mod.default({ particleCount: 75, spread: 65, origin: { y: 0.6 } }))
        .catch(() => {});
    } catch {
      showToast('Could not record wear.', 'info');
    } finally {
      setIsRecordingWear(false);
    }
  };

  // Handle Undo Wear Action
  const handleUndoWear = async () => {
    if (!dailyFit || !onUndoWear || isRecordingWear || !isWorn) return;
    setIsRecordingWear(true);
    try {
      await onUndoWear();
    } catch {
      showToast('Could not undo wear log.', 'info');
    } finally {
      setIsRecordingWear(false);
    }
  };

  // Handle Save Action
  const handleSave = async () => {
    if (!outfit?.id || isSaving) return;
    setIsSaving(true);
    try {
      if (isSaved) {
        setIsSaved(false);
        showToast('Outfit removed from saved collection.', 'info');
      } else {
        await api.recommendations.sendFeedback(dailyFit!.id, 'save', 'saved_outfit');
        setIsSaved(true);
        showToast('Outfit saved to your wardrobe!', 'success');
      }
    } catch {
      showToast('Could not update saved status.', 'info');
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <section className="space-y-4">
      {/* Section Heading */}
      <div className="flex flex-row items-start sm:items-end justify-between gap-3 pb-3 border-b border-[#DDD8CC] dark:border-[#343B36]">
        <div className="min-w-0">
          <h2 className="text-2xl sm:text-3xl font-serif font-medium text-[#232923] dark:text-[#F5F1E8] tracking-tight leading-tight">
            Today&apos;s Outfit
          </h2>
          <p className="text-xs sm:text-sm font-sans text-[#656A63] dark:text-[#A3ABA5] mt-0.5">
            Matched to your wardrobe, occasion, and weather.
          </p>
        </div>

        {/* Weather Chip (toggles mobile WeatherCard on < xl screens) */}
        <button
          type="button"
          onClick={() => setShowMobileWeather((v) => !v)}
          className="flex items-center gap-1.5 bg-[#FFFFFF] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] px-3 py-1.5 rounded-[3px] text-xs font-sans shrink-0 cursor-pointer xl:cursor-default"
        >
          <CloudSun className="w-4 h-4 text-[#23483E] dark:text-[#79A896] shrink-0" />
          <span className="font-medium text-[#232923] dark:text-[#F5F1E8] whitespace-nowrap">
            {weather?.city && weatherStatus === 'available'
              ? `${weather.city} · ${weather.temp}°C`
              : 'Turn on Location'}
          </span>
        </button>
      </div>

      {showMobileWeather && (
        <div className="xl:hidden">
          <WeatherCard />
        </div>
      )}

      {/* Main Recommendation Frame */}
      <div className="rounded-[4px] bg-[#FFFFFF] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] overflow-hidden transition-all">
        {/* Header Bar */}
        <div className="bg-[#EFEAE0]/70 dark:bg-[#262C28] px-4 sm:px-7 py-3 text-[#232923] dark:text-[#F5F1E8] flex items-center justify-between border-b border-[#DDD8CC] dark:border-[#343B36]">
          <div className="flex items-center gap-2">
            <SunMedium className="w-3.5 h-3.5 text-[#23483E] dark:text-[#79A896]" />
            <span className="text-xs font-semibold text-[#232923] dark:text-[#F5F1E8]">
              {activeOccasion || outfit?.occasion || 'Everyday'}
            </span>
          </div>

          {dailyFit?.score && dailyFit.score > 0 ? (
            <span className="text-xs tabular-nums font-semibold px-2.5 py-0.5 rounded-[2px] bg-[#FFFFFF] dark:bg-[#171A18] text-[#23483E] dark:text-[#79A896] border border-[#DDD8CC] dark:border-[#343B36]">
              {dailyFit.score}% Match
            </span>
          ) : null}
        </div>

        <div className="p-4 sm:p-8 space-y-5 sm:space-y-6">
          {weatherStatus !== 'available' && !weather?.city && (
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-3.5 rounded-[3px] bg-[#F5F1E8] dark:bg-[#262C28] border border-[#DDD8CC] dark:border-[#343B36]">
              <div className="flex items-start sm:items-center gap-2.5 text-xs text-[#232923] dark:text-[#F5F1E8]">
                <Navigation className="w-4 h-4 text-[#23483E] dark:text-[#79A896] shrink-0 mt-0.5 sm:mt-0" />
                <span>Turn on location for weather-based outfit predictions.</span>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() => toggleLiveLocation(true)}
                  className="px-3 py-1.5 rounded-[2px] bg-[#232923] hover:bg-[#23483E] dark:bg-[#F5F1E8] dark:text-[#232923] text-white text-xs font-semibold transition-colors cursor-pointer"
                >
                  Turn on Location
                </button>
                <button
                  type="button"
                  onClick={() => setShowMobileWeather(true)}
                  className="xl:hidden px-3 py-1.5 rounded-[2px] border border-[#DDD8CC] dark:border-[#343B36] text-xs font-medium text-[#232923] dark:text-[#F5F1E8] cursor-pointer"
                >
                  Search City
                </button>
              </div>
            </div>
          )}

          {/* EMPTY STATE 1: WARDROBE EMPTY */}
          {wardrobeCount === 0 ? (
            <div className="text-center py-12 space-y-4">
              <div className="w-12 h-12 rounded-[2px] bg-[#F5F1E8] dark:bg-[#181614] border border-[#EFEAE0] dark:border-[#343B36] flex items-center justify-center mx-auto text-[#23483E] dark:text-[#C2AB95]">
                <Shirt className="w-6 h-6" />
              </div>
              <div className="space-y-1">
                <h3 className="font-sans font-bold text-xl text-[#232923] dark:text-[#F5F1E8]">
                  Your wardrobe is empty
                </h3>
                <p className="text-xs sm:text-sm text-[#656A63] dark:text-[#A3ABA5] max-w-sm mx-auto font-sans leading-relaxed">
                  Add your clothing pieces to get daily outfit recommendations.
                </p>
              </div>
              <Button
                variant="primary"
                size="md"
                onClick={() => navigate('/wardrobe')}
                className="font-sans uppercase tracking-[0.14em] text-xs !bg-[#232923] hover:!bg-[#23483E] !text-white"
              >
                Add First Item
              </Button>
            </div>
          ) : isGenerating && !dailyFit ? (
            <div className="space-y-5 py-2" aria-label="Loading today's outfit">
              <div className="space-y-2">
                <div className="h-7 w-56 rounded-[3px] bg-[#EFEAE0] dark:bg-[#282522] animate-pulse" />
                <div className="h-4 w-80 max-w-full rounded-[3px] bg-[#EFEAE0]/70 dark:bg-[#282522]/70 animate-pulse" />
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3.5">
                {[0, 1, 2, 3].map((idx) => (
                  <div
                    key={idx}
                    className="rounded-[3px] border border-[#DDD8CC] dark:border-[#343B36] overflow-hidden bg-[#F5F1E8] dark:bg-[#171A18]"
                  >
                    <div className="aspect-[3/4] bg-[#EFEAE0] dark:bg-[#282522] animate-pulse" />
                    <div className="p-3 space-y-1.5">
                      <div className="h-3.5 w-3/4 rounded bg-[#EFEAE0] dark:bg-[#282522] animate-pulse" />
                      <div className="h-3 w-1/2 rounded bg-[#EFEAE0]/70 dark:bg-[#282522]/70 animate-pulse" />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ) : dailyFitError && !dailyFit ? (
            // FAILED STATE WITH RETRY ACTION
            <div className="text-center py-12 space-y-4">
              <div className="w-12 h-12 rounded-[2px] bg-[#EFEAE0] dark:bg-[#181614] border border-[#EFEAE0] dark:border-[#343B36] flex items-center justify-center mx-auto text-[#23483E] dark:text-[#C2AB95]">
                <AlertCircle className="w-6 h-6" />
              </div>
              <div className="space-y-1">
                <h3 className="font-serif text-2xl text-[#232923] dark:text-[#F5F1E8]">
                  Could Not Generate Outfit
                </h3>
                <p className="text-xs sm:text-sm text-[#A68B72] dark:text-[#B8A99A] max-w-sm mx-auto font-sans leading-relaxed">
                  {dailyFitError}
                </p>
              </div>
              <div className="flex items-center justify-center gap-2.5 pt-1">
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => (onRetry ? onRetry() : onRegenerate())}
                  className="font-sans uppercase tracking-[0.14em] text-xs !bg-[#232923] hover:!bg-[#23483E] !text-white"
                  icon={<RefreshCw className="w-3.5 h-3.5" />}
                >
                  Retry Recommendation
                </Button>
              </div>
            </div>
          ) : dailyFit?.status === 'no_items' ? (
            // EMPTY STATE 2: NO SUITABLE PIECES FOR OCCASION
            <div className="text-center py-12 space-y-4">
              <div className="w-12 h-12 rounded-[2px] bg-[#F5F1E8] dark:bg-[#181614] border border-[#EFEAE0] dark:border-[#343B36] flex items-center justify-center mx-auto text-[#23483E] dark:text-[#C2AB95]">
                <Shirt className="w-6 h-6" />
              </div>
              <div>
                <h3 className="font-serif text-2xl text-[#232923] dark:text-[#F5F1E8]">
                  No suitable pieces found for {activeOccasion || 'Everyday'}
                </h3>
                <p className="text-xs sm:text-sm text-[#A68B72] dark:text-[#B8A99A] max-w-sm mx-auto mt-1 font-sans leading-relaxed">
                  {dailyFit.emptyReason?.message ||
                    `Your wardrobe has no verified items suitable for ${activeOccasion || 'Everyday'} yet.`}
                </p>
              </div>
              <div className="flex items-center justify-center gap-2.5 pt-1 flex-wrap">
                {dailyFit.emptyReason?.action === 'review_pending' ? (
                  <Button
                    variant="primary"
                    size="sm"
                    onClick={() => navigate('/wardrobe?tab=pending')}
                    className="font-sans uppercase tracking-[0.14em] text-xs !bg-[#232923] !text-white"
                  >
                    Review Pending Garments
                  </Button>
                ) : dailyFit.emptyReason?.action === 'laundry' ? (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => navigate('/wardrobe?tab=accepted')}
                    className="font-sans uppercase tracking-[0.14em] text-xs border-[#B8A99A]"
                  >
                    Check Laundry Status
                  </Button>
                ) : (
                  <>
                    <Button
                      variant="primary"
                      size="sm"
                      onClick={() => navigate('/wardrobe')}
                      className="font-sans uppercase tracking-[0.14em] text-xs !bg-[#232923] !text-white"
                    >
                      Add Clothing Pieces
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => navigate('/insights?tab=gaps')}
                      className="font-sans uppercase tracking-[0.14em] text-xs border-[#B8A99A]"
                    >
                      View Wardrobe Gap
                    </Button>
                  </>
                )}
              </div>
            </div>
          ) : outfit && pieces.length > 0 ? (
            // SUCCESSFUL RECOMMENDATION VIEW
            <>
              {(dailyFit?.status === 'no_fresh_combinations' || dailyFit?.status === 'reused' || dailyFit?.status === 'limited' || dailyFit?.isReused) && (
                <div className="p-3.5 rounded-[3px] bg-[#EFEAE0] dark:bg-[#181614] border border-[#C2AB95]/60 dark:border-[#4A443E] flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 text-xs">
                  <div className="flex items-start gap-2.5 text-[#232923] dark:text-[#F5F1E8]">
                    <AlertCircle className="w-4 h-4 text-[#23483E] dark:text-[#C2AB95] shrink-0 mt-0.5" />
                    <span>
                      {dailyFit?.reusedReason ||
                        dailyFit?.emptyReason?.message ||
                        'Some clothing items had to be reused because fresh combinations in your current wardrobe are limited.'}
                    </span>
                  </div>
                  <button
                    onClick={() => navigate('/wardrobe')}
                    className="text-xs font-semibold uppercase tracking-[0.1em] text-[#23483E] dark:text-[#C2AB95] hover:underline shrink-0 self-start sm:self-auto cursor-pointer"
                  >
                    Add Pieces →
                  </button>
                </div>
              )}

              {/* Look Header & Stylist Note */}
              <div className="flex flex-col sm:flex-row sm:items-baseline justify-between gap-2">
                <div>
                  <h3 className="text-2xl sm:text-3xl font-serif font-medium text-[#232923] dark:text-[#F5F1E8] tracking-tight">
                    {outfit.title || 'Curated Contemporary Look'}
                  </h3>
                  <p className="text-xs sm:text-sm text-[#656A63] dark:text-[#A3ABA5] mt-1 leading-relaxed font-sans max-w-2xl">
                    {dailyFit?.reasons?.[0] ||
                      'Color-coordinated palette tailored for your lifestyle and ambient weather context.'}
                  </p>
                </div>

                <button
                  onClick={() => navigate('/daily-fit')}
                  className="text-xs font-semibold self-start sm:self-auto text-[#23483E] dark:text-[#79A896] hover:text-[#232923] dark:hover:text-[#F5F1E8] font-sans flex items-center gap-1 cursor-pointer transition-colors"
                >
                  <span>Daily Fit Studio</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>

              {/* Garment Composition Gallery (Editorial Cards) */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 sm:gap-3.5">
                {pieces.map((piece) => {
                  const pieceImg =
                    resolveImageUrl(piece.preferredImageUrl || piece.image) || FALLBACK_POST_IMAGE;
                  return (
                    <div
                      key={piece.id}
                      onClick={() => navigate('/daily-fit')}
                      className="rounded-[3px] border border-[#DDD8CC] dark:border-[#343B36] overflow-hidden bg-[#F5F1E8] dark:bg-[#171A18] cursor-pointer group hover:border-[#23483E] dark:hover:border-[#79A896] transition-all duration-200"
                    >
                      <div className="aspect-[3/4] bg-[#EFEAE0] dark:bg-[#1F2421] overflow-hidden relative">
                        <img
                          src={pieceImg}
                          alt={piece.name}
                          loading="lazy"
                          decoding="async"
                          className="w-full h-full object-cover group-hover:scale-[1.03] transition-transform duration-200 ease-out"
                        />
                        {piece.color && (
                          <div className="absolute top-2 left-2 px-2 py-0.5 rounded-[1px] bg-[#232923]/80 backdrop-blur-xs text-[9px] font-sans uppercase tracking-[0.14em] text-white">
                            {piece.color}
                          </div>
                        )}
                      </div>
                      <div className="p-3">
                        <p className="text-[10px] font-sans font-semibold uppercase tracking-[0.14em] text-[#23483E] dark:text-[#C2AB95] truncate">
                          {piece.category || 'Piece'}
                        </p>
                        <p className="text-xs font-semibold text-[#232923] dark:text-[#F5F1E8] truncate mt-0.5 font-sans">
                          {piece.name}
                        </p>
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Action Toolbar */}
              <div className="pt-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-t border-[#EFEAE0] dark:border-[#343B36]">
                <div className="grid grid-cols-2 sm:flex sm:flex-wrap items-center gap-2 sm:gap-2.5 w-full sm:w-auto">
                  {/* Primary Action: View Outfit */}
                  <Button
                    variant="primary"
                    size="md"
                    onClick={() => navigate('/daily-fit')}
                    className="w-full sm:w-auto font-sans uppercase tracking-[0.12em] text-xs !bg-[#232923] hover:!bg-[#23483E] !text-white"
                  >
                    View Outfit
                  </Button>

                  {/* Secondary Action: Wear This Outfit / Undo Wore */}
                  <Button
                    variant="secondary"
                    size="md"
                    onClick={handleWear}
                    disabled={isRecordingWear || isWorn || dailyFit?.canWear === false}
                    className={`w-full sm:w-auto ${isWorn ? '!bg-emerald-700 !text-white' : '!bg-[#EFEAE0] dark:!bg-[#2A2622] !text-[#232923] dark:!text-[#F5F1E8]'} font-sans uppercase tracking-[0.12em] text-xs`}
                    icon={isWorn ? <Check className="w-3.5 h-3.5" /> : <Shirt className="w-3.5 h-3.5" />}
                  >
                    {isWorn ? '✓ Worn Today' : 'Wear Outfit'}
                  </Button>

                  {isWorn && onUndoWear && (
                    <Button
                      variant="outline"
                      size="md"
                      onClick={handleUndoWear}
                      disabled={isRecordingWear}
                      className="w-full sm:w-auto font-sans uppercase tracking-[0.12em] text-xs border-[#23483E]/50 text-[#23483E] dark:text-[#79A896] hover:bg-[#23483E]/10"
                      icon={<RotateCcw className="w-3.5 h-3.5" />}
                    >
                      Undo Wore
                    </Button>
                  )}

                  {/* Secondary Action: Regenerate */}
                  <Button
                    variant="outline"
                    size="md"
                    onClick={onRegenerate}
                    disabled={isGenerating}
                    className="w-full sm:w-auto font-sans uppercase tracking-[0.12em] text-xs border-[#B8A99A] dark:border-[#4A443E]"
                    icon={<RefreshCw className={`w-3.5 h-3.5 ${isGenerating ? 'animate-spin' : ''}`} />}
                  >
                    Regenerate
                  </Button>

                  {/* Secondary Action: Save */}
                  <Button
                    variant="outline"
                    size="md"
                    onClick={handleSave}
                    disabled={isSaving}
                    className={`w-full sm:w-auto font-sans uppercase tracking-[0.12em] text-xs border-[#B8A99A] dark:border-[#4A443E] ${isSaved ? '!text-[#23483E] dark:!text-[#C2AB95]' : ''}`}
                    icon={<Bookmark className={`w-3.5 h-3.5 ${isSaved ? 'fill-current' : ''}`} />}
                  >
                    {isSaved ? 'Saved' : 'Save'}
                  </Button>
                </div>

                <div className="flex items-center justify-end sm:justify-start gap-3">
                  <button
                    onClick={() => navigate('/daily-fit')}
                    className="text-xs font-sans font-semibold text-[#23483E] dark:text-[#C2AB95] hover:underline flex items-center gap-1 cursor-pointer"
                  >
                    <ArrowLeftRight className="w-3.5 h-3.5" />
                    <span>Swap a Piece</span>
                  </button>
                </div>
              </div>
            </>
          ) : null}
        </div>
      </div>

      {/* Expanded Daily Suggestions Sections (Complete the Look, Weather Essentials, Gaps, Discover) */}
      {dailyFit && <DailySuggestionsSections recommendation={dailyFit} compact={true} />}
    </section>
  );
};
