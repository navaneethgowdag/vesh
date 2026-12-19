import React, { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bookmark, Check, Trash2, SunMedium, AlertCircle } from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { EditorialPageHeader } from '../components/editorial/EditorialPageHeader';
import { Button } from '../components/ui/Button';
import { PullToRefresh } from '../components/ui/PullToRefresh';
import { OutfitComposition, OutfitPieceItem } from '../components/outfit/OutfitComposition';
import { useApp } from '../context/AppContext';
import { localDateKey } from '../utils/localDates';
import { api } from '../services/api';

interface SavedOutfitRecord {
  id: string;
  name?: string;
  description?: string;
  occasion?: string;
  season?: string;
  compatibility_score?: number;
  created_at?: string;
  clothing_items?: OutfitPieceItem[];
}

export const SavedCollection: React.FC = () => {
  const { showToast, refreshData } = useApp();
  const navigate = useNavigate();

  const [outfits, setOutfits] = useState<SavedOutfitRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [wornToday, setWornToday] = useState<Set<string>>(new Set());
  const [busyId, setBusyId] = useState<string | null>(null);

  const loadSaved = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    setError(null);
    try {
      const today = localDateKey();
      const [data, events] = await Promise.all([
        api.outfits.listSaved(),
        api.calendar.listEvents(today, today, 'completed', 'tailorbird').catch(() => null),
      ]);
      if (events) setWornToday(new Set(events.map(e => e.outfitId || e.outfit_id || '')));
      setOutfits(Array.isArray(data) ? data : []);
    } catch (err: any) {
      setError(err?.message || 'Could not load your saved outfits.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSaved();
    const onFocus = () => loadSaved(true);
    window.addEventListener('focus', onFocus);
    return () => window.removeEventListener('focus', onFocus);
  }, [loadSaved]);

  const handleWearLook = async (outfit: SavedOutfitRecord) => {
    setBusyId(outfit.id);
    try {
      const undo = wornToday.has(outfit.id);
      await api.outfits.markAsWorn(outfit.id, localDateKey(), undo);
      setWornToday(previous => {
        const updated = new Set(previous);
        if (undo) updated.delete(outfit.id);
        else updated.add(outfit.id);
        return updated;
      });
      showToast(undo ? 'Wear removed from today’s calendar.' : 'Outfit logged as worn today.', 'success');
      await refreshData();
    } catch (err: any) {
      showToast(err?.message || 'Could not mark outfit as worn.', 'info');
    } finally {
      setBusyId(null);
    }
  };

  const handleUnsave = async (outfit: SavedOutfitRecord) => {
    setBusyId(outfit.id);
    try {
      await api.outfits.unsave(outfit.id);
      setOutfits((prev) => prev.filter((o) => o.id !== outfit.id));
      showToast('Removed from Saved Collection.', 'info');
    } catch (err: any) {
      showToast(err?.message || 'Could not remove saved outfit.', 'info');
    } finally {
      setBusyId(null);
    }
  };

  return (
    <AppShell>
      <PullToRefresh onRefresh={() => loadSaved(true)}>
        <div className="space-y-8 pb-20">
          <EditorialPageHeader
            title="Saved"
            italicTitle="Collection"
            description="Outfits you bookmarked for quick daily rotation."
            actions={
              <Button
                variant="outline"
                size="sm"
                onClick={() => navigate('/daily-fit')}
                icon={<SunMedium className="w-4 h-4" />}
              >
                Today&apos;s Daily Fit
              </Button>
            }
          />

          {loading ? (
            <div className="grid grid-cols-1 gap-6">
              {[1, 2].map((idx) => (
                <div
                  key={idx}
                  className="p-6 rounded-[4px] bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] space-y-4 animate-pulse"
                >
                  <div className="h-5 w-48 bg-[#EFEAE0] dark:bg-[#262C28] rounded-[2px]" />
                  <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4">
                    {[1, 2, 3].map((p) => (
                      <div key={p} className="aspect-[3/4] rounded-[4px] bg-[#EFEAE0] dark:bg-[#262C28]" />
                    ))}
                  </div>
                </div>
              ))}
            </div>
          ) : error ? (
            <div className="p-8 rounded-[4px] bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] text-center space-y-3">
              <AlertCircle className="w-8 h-8 text-[#B44D4D] mx-auto" />
              <h2 className="text-lg font-display font-semibold text-[#232923] dark:text-[#F5F1E8]">
                Unable to load saved outfits
              </h2>
              <p className="text-sm text-[#656A63] dark:text-[#A3ABA5] max-w-md mx-auto">
                {error}
              </p>
              <Button variant="primary" size="sm" onClick={() => loadSaved()}>
                Try Again
              </Button>
            </div>
          ) : outfits.length === 0 ? (
            <div className="py-16 px-6 rounded-[4px] bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] text-center space-y-4">
              <Bookmark className="w-9 h-9 text-[#23483E] dark:text-[#79A896] mx-auto opacity-75" />
              <div className="space-y-1.5">
                <h2 className="text-xl font-display font-semibold text-[#232923] dark:text-[#F5F1E8]">
                  No saved outfits yet
                </h2>
                <p className="text-sm text-[#656A63] dark:text-[#A3ABA5] max-w-md mx-auto">
                  Save any look from Daily Fit to keep your favorite combinations ready to wear.
                </p>
              </div>
              <Button variant="primary" size="md" onClick={() => navigate('/daily-fit')}>
                Explore Today&apos;s Outfit
              </Button>
            </div>
          ) : (
            <div className="space-y-6">
              {outfits.map((outfit, idx) => {
                const items = Array.isArray(outfit.clothing_items) ? outfit.clothing_items : [];
                const isBusy = busyId === outfit.id;
                const cardAccents = [
                  'border-t-4 border-t-[#EBD386]',
                  'border-t-4 border-t-[#A3B8CE]',
                  'border-t-4 border-t-[#E3B29D]',
                  'border-t-4 border-t-[#23483E]',
                ];

                return (
                  <article
                    key={outfit.id}
                    className={`p-5 sm:p-6 rounded-[4px] bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] space-y-5 transition-colors ${cardAccents[idx % cardAccents.length]}`}
                  >
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-[#DDD8CC] dark:border-[#343B36]">
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <h2 className="text-lg sm:text-xl font-display font-semibold text-[#232923] dark:text-[#F5F1E8]">
                            {outfit.name || `${outfit.occasion || 'Everyday'} Outfit`}
                          </h2>
                          {outfit.occasion && (
                            <span className="px-2.5 py-0.5 rounded-[2px] bg-[#DCE7E2] dark:bg-[#1D3830] text-[#23483E] dark:text-[#79A896] text-xs font-medium">
                              {outfit.occasion}
                            </span>
                          )}
                        </div>
                        {outfit.description && (
                          <p className="text-sm text-[#656A63] dark:text-[#A3ABA5]">
                            {outfit.description}
                          </p>
                        )}
                      </div>

                      <div className="flex items-center gap-2 shrink-0">
                        <Button
                          variant="primary"
                          size="sm"
                          disabled={!!busyId || (!wornToday.has(outfit.id) && items.length === 0)}
                          onClick={() => handleWearLook(outfit)}
                          icon={<Check className="w-4 h-4" />}
                        >
                          {wornToday.has(outfit.id) ? 'Undo wear' : 'Wear This Look'}
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          disabled={isBusy}
                          onClick={() => handleUnsave(outfit)}
                          aria-label={`Remove ${outfit.name || 'outfit'} from Saved Collection`}
                          icon={<Trash2 className="w-4 h-4" />}
                        >
                          Remove
                        </Button>
                      </div>
                    </div>

                    <OutfitComposition
                      pieces={items}
                      onPieceClick={(piece) => navigate(`/wardrobe/${piece.id}`)}
                    />
                  </article>
                );
              })}
            </div>
          )}
        </div>
      </PullToRefresh>
    </AppShell>
  );
};
