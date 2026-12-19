import { localDateKey, shiftDate } from '../utils/localDates';
import React, { useState, useRef, useEffect, useMemo, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion, AnimatePresence, useReducedMotion } from 'framer-motion';
import {
  Sparkles,
  Calendar as CalendarIcon,
  Lock,
  Unlock,
  Plus,
  Heart,
  Search,
  ChevronDown,
  MapPin,
  SunMedium,
  Bookmark,
  Check,
  X,
  ArrowUpRight,
  Shirt,
  AlertCircle,
  CheckSquare,
  Trash2,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { GarmentSkeletonGrid } from '../components/ui/LuxuryPageLoader';
import { Button } from '../components/ui/Button';
import { Modal } from '../components/ui/Modal';
import { OutfitComposition, OutfitPieceItem } from '../components/outfit/OutfitComposition';
import { useApp } from '../context/AppContext';
import {
  ClothingItem,
  VaultEventPrepResponse,
  CalendarEvent,
  Recommendation,
} from '../types';
import { api, apiCache } from '../services/api';
import { getGarmentCategoryLabel } from '../utils/garmentName';
import { EVENT_ATTENDEE_ROLES } from '../constants/occasions';
import { resolveImageUrl, FALLBACK_POST_IMAGE } from '../utils/imageUrl';
import { useSignedMediaUrl } from '../utils/mediaDelivery';
import { cn } from '../utils/cn';

const VaultGarmentImage: React.FC<{ item: ClothingItem; alt: string; className?: string }> = ({
  item,
  alt,
  className = '',
}) => {
  const { src, handleImageError } = useSignedMediaUrl(
    item.thumbnailUrl || item.preferredImageUrl || item.image,
    FALLBACK_POST_IMAGE,
    item.mediaAssetId,
    item.signedImageUrl
  );
  return (
    <img
      src={src}
      alt={alt}
      loading="lazy"
      decoding="async"
      onError={handleImageError}
      className={className}
    />
  );
};

type VaultView = 'collection' | 'style';
type SortOption = 'newest' | 'most_worn' | 'least_worn';

function getCategoryBucket(category?: string | null): string {
  const c = (category || '').toLowerCase();
  if (/saree|lehenga|kurta|kurti|sherwani|salwar|churidar|dupatta|ethnic/.test(c)) return 'Traditional';
  if (/dress|jumpsuit|romper|gown/.test(c)) return 'Complete Outfits';
  if (/blazer|jacket|coat|cardigan|sweater|outerwear|vest|waistcoat/.test(c)) return 'Outerwear';
  if (/shoe|sneaker|boot|heel|sandal|loafer|oxford|derby|mojari|jutti|flat|footwear/.test(c)) return 'Footwear';
  if (/pant|trouser|jean|chino|skirt|short|bottom/.test(c)) return 'Bottoms';
  if (/bag|handbag|watch|belt|scarf|tie|jewel|sunglass|hat|accessor/.test(c)) return 'Accessories';
  return 'Tops';
}

export const OccasionVault: React.FC = () => {
  const {
    wardrobe,
    showToast,
    refreshData,
    deleteMultipleClothingItems,
    weather,
    weatherDisabled,
    weatherStatus,
    isWeatherLoading,
    requestWeather,
    toggleLiveLocation,
    selectedCity,
    isLiveLocation,
    liveCoordinates,
  } = useApp();
  const navigate = useNavigate();
  const prefersReducedMotion = useReducedMotion();

  // Primary View Tabs: My Collection (default) vs Style an Occasion
  const [activeView, setActiveView] = useState<VaultView>('collection');

  // Vault Items State
  const [vaultItems, setVaultItems] = useState<ClothingItem[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [activeCategory, setActiveCategory] = useState<string>('All');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [sortBy, setSortBy] = useState<SortOption>('newest');

  // Detail Drawer / Modal State
  const [detailItem, setDetailItem] = useState<ClothingItem | null>(null);
  const [selectionMode, setSelectionMode] = useState(false);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [isBulkDeleting, setIsBulkDeleting] = useState(false);
  const [confirmBulkDelete, setConfirmBulkDelete] = useState(false);

  const toggleSelect = (itemId: string) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(itemId)) next.delete(itemId);
      else next.add(itemId);
      return next;
    });
    setConfirmBulkDelete(false);
  };

  const exitSelectionMode = () => {
    setSelectionMode(false);
    setSelectedIds(new Set());
    setConfirmBulkDelete(false);
  };

  const handleBulkDeleteVault = async () => {
    if (selectedIds.size === 0 || isBulkDeleting) return;
    setIsBulkDeleting(true);
    try {
      const res = await deleteMultipleClothingItems(Array.from(selectedIds));
      if (res.deletedCount > 0) {
        setVaultItems((prev) => prev.filter((it) => !selectedIds.has(it.id)));
      }
      exitSelectionMode();
    } finally {
      setIsBulkDeleting(false);
    }
  };

  // Add to Vault Modal State (from Daily Rotation)
  const [addModalOpen, setAddModalOpen] = useState<boolean>(false);
  const [addSearch, setAddSearch] = useState<string>('');
  const [addingId, setAddingId] = useState<string | null>(null);

  // Style an Occasion State (Luxury Vault exclusive)
  const [occasionOptions, setOccasionOptions] = useState<
    {
      occasion: string;
      label: string;
      status: 'available' | 'limited' | 'insufficient';
      missing_category?: string | null;
      message?: string | null;
    }[]
  >([]);
  const [selectedOccasion, setSelectedOccasion] = useState<string>('Wedding');
  const [eventDate, setEventDate] = useState<string>(
    shiftDate(localDateKey(), 7)
  );
  const [attendeeRole, setAttendeeRole] = useState<string>('guest');
  const [prepExpanded, setPrepExpanded] = useState<boolean>(false);
  const [upcomingEvents, setUpcomingEvents] = useState<CalendarEvent[]>([]);
  const [selectedEventId, setSelectedEventId] = useState<string>('');
  const [prepResult, setPrepResult] = useState<VaultEventPrepResponse | null>(null);

  const [vaultRec, setVaultRec] = useState<Recommendation | null>(null);
  const [recLoading, setRecLoading] = useState<boolean>(false);
  const [recSaved, setRecSaved] = useState<boolean>(false);
  const [isSavingRec, setIsSavingRec] = useState<boolean>(false);

  const requestId = useRef(0);
  const [vaultError, setVaultError] = useState(false);
  const fetchVaultData = useCallback(async () => {
    const id = ++requestId.current;
    setVaultError(false);
    try {
      const items = await api.vault.getItems();
      if (id !== requestId.current) return;
      setVaultItems(items);
      setIsLoading(false);
    } catch {
      if (id === requestId.current) {
        setVaultError(true);
        setIsLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void fetchVaultData();
    return () => { requestId.current += 1; };
  }, [fetchVaultData]);

  // Do not start a second wardrobe query or load the calendar for collection browsing.
  useEffect(() => {
    if (activeView !== 'style' || !vaultItems.length) return;
    let active = true;
    void api.recommendations.getOccasionAvailability('luxury_vault').then(avail => {
      if (!active || !avail?.occasions) return;
      setOccasionOptions(avail.occasions);
      const ready = avail.occasions.find(o => o.status !== 'insufficient');
      if (ready) setSelectedOccasion(prev => avail.occasions.some(o => o.occasion === prev && o.status !== 'insufficient') ? prev : ready.occasion);
    }).catch(() => {});
    return () => { active = false; };
  }, [activeView, vaultItems]);

  // Load upcoming special events from Calendar (excluding wear-history logs)
  useEffect(() => {
    if (activeView !== 'style') return;
    let active = true;
    const todayStr = localDateKey();
    const endStr = shiftDate(todayStr, 45);
    api.calendar
      .listEvents(todayStr, endStr)
      .then((events) => {
        const upcoming = (events || []).filter(
          (ev) => ev.status !== 'completed' && ev.status !== 'cancelled' && (ev as any).source !== 'wear_log'
        );
        if (active) setUpcomingEvents(upcoming);
      })
      .catch(() => {});
    return () => { active = false; };
  }, [activeView]);

  // Dynamic Categories derived from actual vault items
  const availableCategories = useMemo(() => {
    const order = ['Tops', 'Bottoms', 'Complete Outfits', 'Outerwear', 'Traditional', 'Footwear', 'Accessories'];
    const present = new Set(vaultItems.map((it) => getCategoryBucket(it.category)));
    return ['All', ...order.filter((c) => present.has(c))];
  }, [vaultItems]);

  useEffect(() => {
    if (!availableCategories.includes(activeCategory)) {
      setActiveCategory('All');
    }
  }, [availableCategories, activeCategory]);

  // Filtered & sorted luxury garments
  const filteredItems = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const list = vaultItems.filter((item) => {
      if (activeCategory !== 'All' && getCategoryBucket(item.category) !== activeCategory) {
        return false;
      }
      if (q) {
        const label = getGarmentCategoryLabel(item.category).toLowerCase();
        const color = (item.color || '').toLowerCase();
        const brand = (item.brand || '').toLowerCase();
        if (!label.includes(q) && !color.includes(q) && !brand.includes(q)) return false;
      }
      return true;
    });

    if (sortBy === 'most_worn') {
      return [...list].sort((a, b) => (b.timesWorn || 0) - (a.timesWorn || 0));
    }
    if (sortBy === 'least_worn') {
      return [...list].sort((a, b) => (a.timesWorn || 0) - (b.timesWorn || 0));
    }
    return list;
  }, [vaultItems, activeCategory, searchQuery, sortBy]);

  // Eligible Daily Rotation items for "Add to Vault"
  const dailyRotationCandidates = useMemo(() => {
    const vaultIds = new Set(vaultItems.map((v) => v.id));
    const q = addSearch.trim().toLowerCase();
    return wardrobe.filter((item) => {
      if (vaultIds.has(item.id)) return false;
      if (item.isVaultItem ?? item.is_vault_item ?? item.isLuxury ?? false) {
        return false;
      }
      if (q) {
        const label = getGarmentCategoryLabel(item.category).toLowerCase();
        const color = (item.color || '').toLowerCase();
        return label.includes(q) || color.includes(q);
      }
      return true;
    });
  }, [wardrobe, vaultItems, addSearch]);

  // Actions: Add to Vault / Remove from Vault / Reserve / Favorite
  const handleAddToVault = async (item: ClothingItem) => {
    if (addingId) return;
    setAddingId(item.id);
    try {
      await api.vault.updateSettings(item.id, {
        is_vault_item: true,
        is_luxury: true,
        wear_tier: 'luxury_special',
        special_use_restriction: 'special_occasions_only',
      } as any);
      apiCache.invalidate('vault');
      apiCache.invalidate('wardrobe');
      apiCache.invalidate('recommendations');
      apiCache.invalidate('planner');
      await Promise.all([fetchVaultData(), refreshData()]);
      showToast(`${getGarmentCategoryLabel(item.category)} added to Occasion Vault.`, 'success');
    } catch {
      showToast('Could not move garment to Occasion Vault.', 'info');
    } finally {
      setAddingId(null);
    }
  };

  const handleMoveToDailyRotation = async (item: ClothingItem) => {
    try {
      await api.vault.updateSettings(item.id, {
        is_vault_item: false,
        is_luxury: false,
        wear_tier: 'daily',
        special_use_restriction: 'none',
      } as any);
      apiCache.invalidate('vault');
      apiCache.invalidate('wardrobe');
      apiCache.invalidate('recommendations');
      apiCache.invalidate('planner');
      setVaultItems((prev) => prev.filter((i) => i.id !== item.id));
      if (detailItem?.id === item.id) setDetailItem(null);
      await Promise.all([fetchVaultData(), refreshData()]);
      showToast('Moved back to Daily Rotation.', 'success');
    } catch {
      showToast('Could not update collection membership.', 'info');
    }
  };

  const handleToggleReserve = async (item: ClothingItem) => {
    const isCurrentlyReserved = (item.reservedStatus || item.reserved_status) === 'reserved';
    const nextReserved = !isCurrentlyReserved;
    try {
      await api.vault.toggleReserve(item.id, {
        reserved: nextReserved,
        reserved_date: nextReserved ? localDateKey() : undefined,
      });
      setVaultItems((prev) =>
        prev.map((i) =>
          i.id === item.id
            ? { ...i, reservedStatus: nextReserved ? 'reserved' : 'available', reserved_status: nextReserved ? 'reserved' : 'available' }
            : i
        )
      );
      if (detailItem?.id === item.id) {
        setDetailItem((prev) =>
          prev ? { ...prev, reservedStatus: nextReserved ? 'reserved' : 'available', reserved_status: nextReserved ? 'reserved' : 'available' } : null
        );
      }
      showToast(
        nextReserved
          ? 'Locked in Occasion Vault. Unlock it anytime to use in event recommendations.'
          : 'Unlocked! Available for Occasion Vault event recommendations.',
        'success'
      );
    } catch {
      showToast('Could not update reservation status.', 'info');
    }
  };

  const handleToggleFavorite = async (item: ClothingItem) => {
    const nextFav = !item.isFavorite;
    try {
      await api.wardrobe.update(item.id, { isFavorite: nextFav });
      setVaultItems((prev) => prev.map((i) => (i.id === item.id ? { ...i, isFavorite: nextFav } : i)));
      if (detailItem?.id === item.id) {
        setDetailItem((prev) => (prev ? { ...prev, isFavorite: nextFav } : null));
      }
    } catch {
      showToast('Could not update favorite.', 'info');
    }
  };

  // Style an Occasion Handler
  const handleStyleOccasion = async () => {
    if (recLoading || vaultItems.length === 0) return;
    setRecLoading(true);
    setRecSaved(false);
    const cityVal = weatherDisabled ? undefined : selectedCity?.trim() || undefined;
    const lat = isLiveLocation && liveCoordinates ? liveCoordinates.latitude : undefined;
    const lon = isLiveLocation && liveCoordinates ? liveCoordinates.longitude : undefined;

    try {
      const [recs, prep] = await Promise.all([
        api.recommendations.generate({
          limit: 1,
          recommendationMode: 'occasion',
          occasion: selectedOccasion,
          targetDate: eventDate || undefined,
          attendeeRole,
          wardrobeGroup: 'luxury_vault',
          includeLuxury: true,
          city: cityVal,
          latitude: lat,
          longitude: lon,
          weatherPreference: weatherDisabled ? 'ignore' : 'automatic',
          forceRegenerate: true,
        }),
        api.vault
          .eventPrep({
            event_name: selectedOccasion,
            occasion: selectedOccasion,
            attendee_role: attendeeRole,
            event_date: eventDate || undefined,
          })
          .catch(() => null),
      ]);
      setVaultRec(recs?.[0] || null);
      setPrepResult(prep);
    } catch {
      showToast("Couldn't curate a luxury outfit right now.", 'info');
    } finally {
      setRecLoading(false);
    }
  };

  const handleSaveVaultOutfit = async () => {
    if (!vaultRec || recSaved || isSavingRec) return;
    setIsSavingRec(true);
    try {
      await api.recommendations.sendFeedback(vaultRec.id, 'save', 'saved_outfit');
      setRecSaved(true);
      apiCache.invalidate('outfits');
      apiCache.invalidate('saved');
      showToast('Saved to your Saved Collection.', 'success');
    } catch {
      showToast("Couldn't save this outfit right now.", 'info');
    } finally {
      setIsSavingRec(false);
    }
  };

  const vaultRecPieces: OutfitPieceItem[] = useMemo(() => {
    const raw = (vaultRec?.outfit as any)?.clothing_items || vaultRec?.outfit?.pieces || [];
    return raw.map((p: any) => ({
      id: String(p.id),
      name: p.name,
      category: p.category,
      color: p.color,
      brand: p.brand,
      image: p.preferred_image_url || p.image_url || p.image || `/api/v1/clothing/${p.id}/image/original`,
      image_url: p.image_url || p.image || p.preferred_image_url,
    }));
  }, [vaultRec]);

  const cardSurfaceTints = [
    'bg-[#E5D5B5]/40 dark:bg-[#26241E]',
    'bg-[#E3B29D]/25 dark:bg-[#26201E]',
    'bg-[#F5F1E8] dark:bg-[#1F2421]',
    'bg-[#DCE7E2]/55 dark:bg-[#1C2521]',
  ];

  return (
    <AppShell>
      <div className="max-w-7xl mx-auto pb-16 space-y-6">
        {/* Compact Editorial Header */}
        <header className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 pb-5 border-b border-[#DDD8CC] dark:border-[#343B36]">
          <div className="space-y-1">
            <div className="flex items-baseline gap-3">
              <h1 className="text-3xl sm:text-4xl font-semibold tracking-tight font-sans text-[#232923] dark:text-[#F5F1E8]">
                Occasion Vault
              </h1>
              <span className="text-xs font-medium text-[#79566E] dark:text-[#E3B29D]">
                {vaultItems.length} {vaultItems.length === 1 ? 'piece' : 'pieces'}
              </span>
            </div>
            <p className="text-sm text-[#656A63] dark:text-[#A3ABA5]">
              Your treasured pieces, reserved for special moments.
            </p>
          </div>

          <Button
            variant="primary"
            size="sm"
            onClick={() => setAddModalOpen(true)}
            className="bg-[#23483E] hover:bg-[#1A362E] text-[#F5F1E8] rounded-[3px] self-start sm:self-auto"
            icon={<Plus className="w-4 h-4" />}
          >
            Add to Vault
          </Button>
        </header>

        {/* Primary View Tabs: My Collection | Style an Occasion */}
        <nav aria-label="Occasion Vault Views" className="flex items-center gap-6 border-b border-[#DDD8CC] dark:border-[#343B36]">
          {[
            { id: 'collection' as const, label: 'My Collection' },
            { id: 'style' as const, label: 'Style an Occasion' },
          ].map((tab) => {
            const active = activeView === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveView(tab.id)}
                className={cn(
                  'relative pb-3 text-sm font-medium transition-colors cursor-pointer',
                  active
                    ? 'text-[#232923] dark:text-[#F5F1E8] font-semibold'
                    : 'text-[#656A63] dark:text-[#A3ABA5] hover:text-[#232923] dark:hover:text-[#F5F1E8]'
                )}
              >
                <span>{tab.label}</span>
                {active && (
                  <motion.div
                    layoutId="vaultTabIndicator"
                    transition={{ duration: prefersReducedMotion ? 0 : 0.25 }}
                    className="absolute left-0 right-0 bottom-0 h-[2px] bg-[#23483E] dark:bg-[#EBD386]"
                  />
                )}
              </button>
            );
          })}
        </nav>

        <AnimatePresence mode="wait">
          {activeView === 'collection' ? (
            /* ================================================================ */
            /* VIEW 1: MY COLLECTION — Image-First Luxury Wardrobe Gallery      */
            /* ================================================================ */
            <motion.section
              key="collection-view"
              initial={prefersReducedMotion ? false : { opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={prefersReducedMotion ? undefined : { opacity: 0, y: -4 }}
              transition={{ duration: 0.22 }}
              className="space-y-6"
            >
              {/* Minimal Category & Search Toolbar */}
              {vaultItems.length > 0 && (
                <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-1.5">
                    {availableCategories.map((cat) => {
                      const active = activeCategory === cat;
                      return (
                        <button
                          key={cat}
                          type="button"
                          onClick={() => setActiveCategory(cat)}
                          className={cn(
                            'px-3 py-1.5 rounded-[3px] text-xs font-medium transition-colors cursor-pointer',
                            active
                              ? 'bg-[#23483E] text-[#F5F1E8]'
                              : 'bg-[#EDE7DA]/70 dark:bg-[#1F2421] text-[#656A63] dark:text-[#A3ABA5] hover:text-[#232923] dark:hover:text-[#F5F1E8]'
                          )}
                        >
                          {cat}
                        </button>
                      );
                    })}
                  </div>

                  <div className="flex items-center gap-2">
                    <div className="relative">
                      <Search className="w-3.5 h-3.5 text-[#656A63] absolute left-2.5 top-1/2 -translate-y-1/2" />
                      <input
                        type="text"
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                        placeholder="Search collection..."
                        className="pl-8 pr-3 py-1.5 text-xs rounded-[3px] bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] text-[#232923] dark:text-[#F5F1E8] focus:outline-none focus:border-[#23483E] w-44"
                      />
                    </div>
                    <select
                      value={sortBy}
                      onChange={(e) => setSortBy(e.target.value as SortOption)}
                      aria-label="Sort collection"
                      className="px-2.5 py-1.5 text-xs rounded-[3px] bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] text-[#232923] dark:text-[#F5F1E8] focus:outline-none focus:border-[#23483E] cursor-pointer"
                    >
                      <option value="newest">Newest</option>
                      <option value="most_worn">Most Worn</option>
                      <option value="least_worn">Least Worn</option>
                    </select>
                  </div>
                </div>
              )}

              {/* Gallery Grid */}
              {vaultError ? (
                <div role="alert" className="p-6">Could not load your Vault. <button className="underline" onClick={() => void fetchVaultData()}>Retry</button></div>
              ) : isLoading ? (
                <GarmentSkeletonGrid count={8} />
              ) : vaultItems.length === 0 ? (
                <div className="text-center py-20 px-6 bg-[#F5F1E8] dark:bg-[#1F2421] rounded-[4px] border border-[#DDD8CC] dark:border-[#343B36] max-w-md mx-auto space-y-3">
                  <div className="w-12 h-12 rounded-[3px] bg-[#57343F]/15 text-[#57343F] dark:text-[#E3B29D] flex items-center justify-center mx-auto">
                    <Shirt className="w-5 h-5" />
                  </div>
                  <h2 className="text-lg font-semibold text-[#232923] dark:text-[#F5F1E8]">
                    Your Occasion Vault is empty.
                  </h2>
                  <p className="text-sm text-[#656A63] dark:text-[#A3ABA5]">
                    Keep your premium and special-occasion pieces here.
                  </p>
                  <Button
                    variant="primary"
                    size="sm"
                    onClick={() => setAddModalOpen(true)}
                    icon={<Plus className="w-3.5 h-3.5" />}
                    className="bg-[#23483E] text-[#F5F1E8] rounded-[3px]"
                  >
                    Add to Vault
                  </Button>
                </div>
              ) : filteredItems.length === 0 ? (
                <div className="text-center py-14 px-6 bg-[#F5F1E8] dark:bg-[#1F2421] rounded-[4px] border border-[#DDD8CC] dark:border-[#343B36] space-y-2">
                  <p className="text-sm text-[#656A63] dark:text-[#A3ABA5]">
                    No pieces match your current filter.
                  </p>
                  <button
                    type="button"
                    onClick={() => {
                      setActiveCategory('All');
                      setSearchQuery('');
                    }}
                    className="text-xs font-medium text-[#23483E] dark:text-[#EBD386] underline cursor-pointer"
                  >
                    Clear filters
                  </button>
                </div>
              ) : (
                <>
                <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
                  <span className="text-xs text-[#656A63] dark:text-[#A3ABA5]">
                    Showing {filteredItems.length} {filteredItems.length === 1 ? 'piece' : 'pieces'}
                  </span>
                  <Button
                    variant={selectionMode ? 'primary' : 'outline'}
                    size="sm"
                    onClick={() => (selectionMode ? exitSelectionMode() : setSelectionMode(true))}
                    className={`rounded-[2px] text-xs ${
                      selectionMode
                        ? 'bg-[#232923] text-white dark:bg-[#F5F1E8] dark:text-[#171A18]'
                        : 'border-[#DDD8CC] dark:border-[#343B36] text-[#232923] dark:text-[#F5F1E8]'
                    }`}
                    icon={<CheckSquare className="w-3.5 h-3.5" />}
                  >
                    {selectionMode ? 'Done' : 'Select Items'}
                  </Button>
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-5">
                  {filteredItems.map((item, idx) => {
                    const catLabel = getGarmentCategoryLabel(item.category);
                    const isReserved = (item.reservedStatus || item.reserved_status) === 'reserved';
                    const surfaceClass = cardSurfaceTints[idx % cardSurfaceTints.length];
                    const isSelected = selectedIds.has(item.id);

                    return (
                      <motion.article
                        key={item.id}
                        initial={prefersReducedMotion ? false : { opacity: 0, y: 10 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ duration: 0.25, delay: prefersReducedMotion ? 0 : Math.min(idx * 0.03, 0.24) }}
                        className="group flex flex-col space-y-2.5"
                      >
                        <div
                          onClick={() => {
                            if (selectionMode) {
                              toggleSelect(item.id);
                            } else {
                              setDetailItem(item);
                            }
                          }}
                          role="button"
                          tabIndex={0}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter' || e.key === ' ') {
                              e.preventDefault();
                              if (selectionMode) toggleSelect(item.id);
                              else setDetailItem(item);
                            }
                          }}
                          className={cn(
                            'relative aspect-[3/4] rounded-[4px] overflow-hidden cursor-pointer transition-all duration-300 border group-hover:shadow-md',
                            selectionMode && isSelected
                              ? 'border-[#23483E] ring-2 ring-[#23483E] dark:border-[#79A896] dark:ring-[#79A896]'
                              : 'border-[#DDD8CC]/70 dark:border-[#343B36] group-hover:border-[#57343F]/40',
                            surfaceClass
                          )}
                        >
                          {selectionMode && (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                toggleSelect(item.id);
                              }}
                              aria-label={isSelected ? `Deselect ${catLabel}` : `Select ${catLabel}`}
                              className={`absolute top-2.5 left-2.5 z-20 w-6 h-6 rounded-[3px] border flex items-center justify-center transition-colors shadow-sm cursor-pointer ${
                                isSelected
                                  ? 'bg-[#23483E] border-[#23483E] text-white'
                                  : 'bg-white/90 dark:bg-[#1F2421]/90 border-[#232923]/30 text-transparent hover:border-[#23483E]'
                              }`}
                            >
                              <Check className="w-3.5 h-3.5" />
                            </button>
                          )}
                          <VaultGarmentImage
                            item={item}
                            alt={catLabel}
                            className="w-full h-full object-contain p-3 transition-transform duration-300 ease-out group-hover:scale-[1.05]"
                          />

                          {isReserved && (
                            <span className="absolute top-2.5 left-2.5 px-2 py-0.5 rounded-[2px] bg-[#57343F] text-[#F5F1E8] text-[10px] font-medium inline-flex items-center gap-1">
                              <Lock className="w-2.5 h-2.5" />
                              Reserved
                            </span>
                          )}

                          <button
                            type="button"
                            aria-label={item.isFavorite ? 'Remove favorite' : 'Favorite piece'}
                            onClick={(e) => {
                              e.stopPropagation();
                              handleToggleFavorite(item);
                            }}
                            className={cn(
                              'absolute top-2.5 right-2.5 w-7 h-7 rounded-full flex items-center justify-center transition-colors cursor-pointer',
                              item.isFavorite
                                ? 'bg-[#57343F] text-[#F5F1E8]'
                                : 'bg-white/85 dark:bg-[#171A18]/85 text-[#656A63] hover:text-[#57343F]'
                            )}
                          >
                            <Heart className={cn('w-3.5 h-3.5', item.isFavorite && 'fill-current')} />
                          </button>
                        </div>

                        <div className="flex items-center justify-between gap-2 px-0.5">
                          <button
                            type="button"
                            onClick={() => setDetailItem(item)}
                            className="text-left min-w-0 cursor-pointer"
                          >
                            <h3 className="text-sm font-medium text-[#232923] dark:text-[#F5F1E8] truncate">
                              {catLabel}
                            </h3>
                            {item.color && (
                              <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] truncate">
                                {item.color}
                              </p>
                            )}
                          </button>

                          <button
                            type="button"
                            onClick={() => handleToggleReserve(item)}
                            title={isReserved ? 'Unlock for event recommendations' : 'Lock in Occasion Vault'}
                            className={cn(
                              'px-2.5 py-1 rounded-[2px] text-[11px] font-medium transition-colors cursor-pointer shrink-0 inline-flex items-center gap-1',
                              isReserved
                                ? 'bg-[#57343F] text-[#F5F1E8] hover:bg-[#42252E]'
                                : 'bg-[#EDE7DA] dark:bg-[#262C28] text-[#232923] dark:text-[#F5F1E8] hover:bg-[#E5D5B5]'
                            )}
                          >
                            {isReserved ? <Unlock className="w-3 h-3" /> : <Lock className="w-3 h-3" />}
                            <span>{isReserved ? 'Unlock' : 'Lock'}</span>
                          </button>
                        </div>
                      </motion.article>
                    );
                  })}
                </div>
                {selectionMode && (
                  <div className="fixed bottom-20 lg:bottom-6 left-1/2 -translate-x-1/2 z-40 w-[calc(100%-2rem)] max-w-2xl rounded-[4px] bg-[#232923] dark:bg-[#1F2421] text-[#F5F1E8] border border-[#3B423B] shadow-2xl px-4 py-3 flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-3">
                      <span className="text-xs font-sans font-semibold">{selectedIds.size} selected</span>
                      <button
                        type="button"
                        onClick={() => {
                          setSelectedIds(new Set(filteredItems.map((i) => i.id)));
                          setConfirmBulkDelete(false);
                        }}
                        className="text-xs font-sans text-[#EBD386] hover:underline cursor-pointer"
                      >
                        Select all ({filteredItems.length})
                      </button>
                      {selectedIds.size > 0 && (
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedIds(new Set());
                            setConfirmBulkDelete(false);
                          }}
                          className="text-xs font-sans text-[#C8BFB3] hover:underline cursor-pointer"
                        >
                          Clear
                        </button>
                      )}
                    </div>
                    <div className="flex items-center gap-2 ml-auto">
                      {!confirmBulkDelete ? (
                        <Button
                          variant="primary"
                          size="sm"
                          disabled={selectedIds.size === 0 || isBulkDeleting}
                          onClick={() => setConfirmBulkDelete(true)}
                          className="rounded-[2px] bg-[#B44D4D] hover:bg-[#993B3B] text-white text-xs font-semibold"
                          icon={<Trash2 className="w-3.5 h-3.5" />}
                        >
                          Delete ({selectedIds.size})
                        </Button>
                      ) : (
                        <div className="flex items-center gap-2">
                          <Button
                            variant="primary"
                            size="sm"
                            isLoading={isBulkDeleting}
                            loadingText="Deleting..."
                            onClick={handleBulkDeleteVault}
                            className="rounded-[2px] bg-[#B44D4D] hover:bg-[#993B3B] text-white text-xs font-semibold"
                            icon={<Trash2 className="w-3.5 h-3.5" />}
                          >
                            Confirm Delete ({selectedIds.size})
                          </Button>
                          <button
                            type="button"
                            onClick={() => setConfirmBulkDelete(false)}
                            className="px-2.5 py-1.5 text-xs text-[#F5F1E8] border border-white/25 rounded-[2px] hover:bg-white/10 cursor-pointer"
                          >
                            Cancel
                          </button>
                        </div>
                      )}
                      <button
                        type="button"
                        onClick={exitSelectionMode}
                        className="p-1.5 text-[#C8BFB3] hover:text-white cursor-pointer"
                        aria-label="Exit selection mode"
                      >
                        <X className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                )}
                </>
              )}
            </motion.section>
          ) : (
            /* ================================================================ */
            /* VIEW 2: STYLE AN OCCASION — Private Styling Studio               */
            /* ================================================================ */
            <motion.section
              key="style-view"
              initial={prefersReducedMotion ? false : { opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={prefersReducedMotion ? undefined : { opacity: 0, y: -4 }}
              transition={{ duration: 0.22 }}
              className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start"
            >
              {/* Left Column: Styling Controls */}
              <div className="lg:col-span-5 rounded-[4px] bg-[#F5F1E8] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] p-5 sm:p-6 space-y-5">
                <div>
                  <h2 className="text-xl font-semibold text-[#232923] dark:text-[#F5F1E8]">
                    Style an Occasion
                  </h2>
                  <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] mt-1">
                    Curated exclusively from your Luxury Clothing collection.
                  </p>
                </div>

                {vaultItems.length === 0 ? (
                  <div className="p-4 rounded-[3px] bg-white dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] space-y-3">
                    <p className="text-xs text-[#656A63] dark:text-[#A3ABA5]">
                      Add garments to your Occasion Vault first to style special-occasion outfits.
                    </p>
                    <Button variant="primary" size="sm" onClick={() => setAddModalOpen(true)}>
                      Add to Vault
                    </Button>
                  </div>
                ) : (
                  <>
                    {/* Data-Driven Occasion Pills */}
                    <div className="space-y-2">
                      <label className="block text-xs font-semibold text-[#232923] dark:text-[#F5F1E8]">
                        Select Occasion
                      </label>
                      <div className="flex flex-wrap gap-2">
                        {(occasionOptions.length > 0
                          ? occasionOptions
                          : [
                              { occasion: 'Wedding', label: 'Wedding', status: 'available' as const },
                              { occasion: 'Festival & Cultural', label: 'Festival', status: 'available' as const },
                              { occasion: 'Formal Event', label: 'Formal', status: 'available' as const },
                              { occasion: 'Party & Night Out', label: 'Party', status: 'available' as const },
                            ]
                        ).map((occ) => {
                          const active = selectedOccasion === occ.occasion;
                          const insufficient = occ.status === 'insufficient';
                          return (
                            <button
                              key={occ.occasion}
                              type="button"
                              onClick={() => setSelectedOccasion(occ.occasion)}
                              className={cn(
                                'px-3 py-1.5 rounded-[3px] text-xs font-medium border transition-colors cursor-pointer',
                                active
                                  ? 'bg-[#57343F] text-[#F5F1E8] border-[#57343F]'
                                  : insufficient
                                    ? 'bg-white/60 dark:bg-[#171A18] text-[#656A63] border-[#DDD8CC] dark:border-[#343B36] opacity-75'
                                    : 'bg-white dark:bg-[#171A18] text-[#232923] dark:text-[#F5F1E8] border-[#DDD8CC] dark:border-[#343B36] hover:border-[#57343F]'
                              )}
                            >
                              {occ.label}
                            </button>
                          );
                        })}
                      </div>
                    </div>

                    {/* Compact Expandable: Prepare for your event */}
                    <div className="rounded-[3px] bg-white/80 dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36]">
                      <button
                        type="button"
                        onClick={() => setPrepExpanded((p) => !p)}
                        className="w-full flex items-center justify-between px-3.5 py-2.5 text-xs font-semibold text-[#232923] dark:text-[#F5F1E8] cursor-pointer"
                      >
                        <span className="inline-flex items-center gap-2">
                          <CalendarIcon className="w-3.5 h-3.5 text-[#79566E]" />
                          Prepare for your event
                        </span>
                        <ChevronDown
                          className={cn(
                            'w-4 h-4 text-[#656A63] transition-transform duration-200',
                            prepExpanded && 'rotate-180'
                          )}
                        />
                      </button>

                      {prepExpanded && (
                        <div className="px-3.5 pb-3.5 pt-1 space-y-3 border-t border-[#DDD8CC]/70 dark:border-[#343B36]">
                          {upcomingEvents.length > 0 && (
                            <div>
                              <label className="block text-[11px] font-medium text-[#656A63] dark:text-[#A3ABA5] mb-1">
                                Upcoming Calendar Event
                              </label>
                              <select
                                value={selectedEventId}
                                onChange={(e) => {
                                  const evId = e.target.value;
                                  setSelectedEventId(evId);
                                  const found = upcomingEvents.find((ev) => ev.id === evId);
                                  if (found) {
                                    if (found.eventDate) setEventDate(found.eventDate);
                                    if (found.occasion) setSelectedOccasion(found.occasion);
                                  }
                                }}
                                className="w-full px-2.5 py-1.5 text-xs rounded-[3px] bg-[#F5F1E8] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] text-[#232923] dark:text-[#F5F1E8]"
                              >
                                <option value="">Custom event details</option>
                                {upcomingEvents.map((ev) => (
                                  <option key={ev.id} value={ev.id}>
                                    {ev.title} ({ev.eventDate})
                                  </option>
                                ))}
                              </select>
                            </div>
                          )}

                          <div className="grid grid-cols-2 gap-2.5">
                            <div>
                              <label className="block text-[11px] font-medium text-[#656A63] dark:text-[#A3ABA5] mb-1">
                                Event Date
                              </label>
                              <input
                                type="date"
                                value={eventDate}
                                onChange={(e) => setEventDate(e.target.value)}
                                className="w-full px-2.5 py-1.5 text-xs rounded-[3px] bg-[#F5F1E8] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] text-[#232923] dark:text-[#F5F1E8]"
                              />
                            </div>
                            <div>
                              <label className="block text-[11px] font-medium text-[#656A63] dark:text-[#A3ABA5] mb-1">
                                Your Role
                              </label>
                              <select
                                value={attendeeRole}
                                onChange={(e) => setAttendeeRole(e.target.value)}
                                className="w-full px-2.5 py-1.5 text-xs rounded-[3px] bg-[#F5F1E8] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] text-[#232923] dark:text-[#F5F1E8]"
                              >
                                {EVENT_ATTENDEE_ROLES.map((r) => (
                                  <option key={r.key} value={r.key}>
                                    {r.name}
                                  </option>
                                ))}
                              </select>
                            </div>
                          </div>

                          {/* Contextual Weather Control */}
                          <div className="flex items-center justify-between pt-1 text-xs">
                            {isWeatherLoading ? (
                              <span className="text-[#656A63] dark:text-[#A3ABA5]">Checking weather...</span>
                            ) : weatherStatus === 'available' && typeof weather?.temp === 'number' ? (
                              <span className="inline-flex items-center gap-1.5 text-[#232923] dark:text-[#F5F1E8]">
                                <SunMedium className="w-3.5 h-3.5 text-[#C96C4B]" />
                                {Math.round(weather.temp)}°C
                                {weather.condition ? ` · ${weather.condition}` : ''}
                                {weather.city ? ` · ${weather.city}` : ''}
                                <button type="button" className="underline" onClick={() => toggleLiveLocation(false)}>Turn off</button>
                              </span>
                            ) : (
                              <button
                                type="button"
                                onClick={() => requestWeather({ useGps: true, force: true })}
                                className="inline-flex items-center gap-1.5 text-[#23483E] dark:text-[#EBD386] font-medium hover:underline cursor-pointer"
                              >
                                <MapPin className="w-3.5 h-3.5" />
                                Enable Location for weather
                              </button>
                            )}
                          </div>
                        </div>
                      )}
                    </div>

                    <Button
                      variant="primary"
                      size="md"
                      disabled={recLoading}
                      onClick={handleStyleOccasion}
                      className="w-full bg-[#23483E] hover:bg-[#1A362E] text-[#F5F1E8] font-semibold"
                      icon={<Sparkles className={cn('w-4 h-4', recLoading && 'animate-spin')} />}
                    >
                      {recLoading ? 'Styling your outfit...' : 'Style Luxury Outfit'}
                    </Button>
                  </>
                )}
              </div>

              {/* Right Column: Editorial Outfit Presentation */}
              <div className="lg:col-span-7 rounded-[4px] bg-[#E5D5B5]/45 dark:bg-[#24201E] border border-[#DDD8CC] dark:border-[#343B36] p-5 sm:p-7 space-y-5 min-h-[340px]">
                <AnimatePresence mode="wait">
                  {recLoading ? (
                    <motion.div
                      key="vault-rec-loading"
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      exit={{ opacity: 0 }}
                      className="grid grid-cols-2 sm:grid-cols-3 gap-4"
                    >
                      {[1, 2, 3].map((n) => (
                        <div
                          key={n}
                          className="aspect-[3/4] rounded-[4px] bg-[#F5F1E8]/80 dark:bg-[#1F2421] animate-pulse"
                        />
                      ))}
                    </motion.div>
                  ) : prepResult?.missing_components.length && !vaultRecPieces.length ? (
                    <div key="incomplete" className="space-y-4">
                      <h3 className="font-serif text-2xl">Complete your look</h3>
                      {prepResult.eligible_vault_items?.length > 0 && <p>Available in Occasion Vault — {prepResult.eligible_vault_items.map(i => i.name).join(', ')}</p>}
                      {prepResult.missing_components.map(m => <p key={m.slot}>{m.message || m.reason}</p>)}
                    </div>
                  ) : vaultRec && vaultRecPieces.length > 0 ? (
                    <motion.div
                      key={vaultRec.id}
                      initial={prefersReducedMotion ? false : { opacity: 0, y: 8 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={prefersReducedMotion ? undefined : { opacity: 0, y: -6 }}
                      transition={{ duration: 0.25 }}
                      className="space-y-5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <span className="text-xs font-medium text-[#57343F] dark:text-[#E3B29D]">
                            {selectedOccasion}
                          </span>
                          <h3 className="text-xl font-semibold text-[#232923] dark:text-[#F5F1E8]">
                            Curated Luxury Look
                          </h3>
                        </div>
                        {vaultRec.status === 'partial_outfit' && (
                          <span className="px-2.5 py-1 rounded-[2px] bg-[#EBD386] text-[#232923] text-xs font-semibold">
                            Partial Outfit
                          </span>
                        )}
                      </div>

                      <OutfitComposition
                        pieces={vaultRecPieces}
                        onPieceClick={(piece) => {
                          const found = vaultItems.find((v) => v.id === piece.id);
                          if (found) setDetailItem(found);
                        }}
                      />

                      {(typeof vaultRec.reasoning === 'string' ? vaultRec.reasoning : vaultRec.reasons?.[0]) && (
                        <p className="text-sm text-[#232923] dark:text-[#F5F1E8] bg-[#F5F1E8]/85 dark:bg-[#1F2421]/80 rounded-[3px] px-4 py-3 border border-[#DDD8CC] dark:border-[#343B36]">
                          {typeof vaultRec.reasoning === 'string' ? vaultRec.reasoning : vaultRec.reasons?.[0]}
                        </p>
                      )}

                      {/* Event Care & Readiness Notes (when available) */}
                      {prepResult && (prepResult.care_reminders?.length > 0 || prepResult.missing_components?.length > 0) && (
                        <div className="rounded-[3px] bg-white/80 dark:bg-[#1F2421] p-4 border border-[#DDD8CC] dark:border-[#343B36] space-y-2 text-xs">
                          {prepResult.care_reminders?.map((note, idx) => (
                            <p key={idx} className="text-[#232923] dark:text-[#F5F1E8]">
                              • {typeof note === 'string' ? note : note.action}
                            </p>
                          ))}
                          {prepResult.missing_components?.map((m, idx) => (
                            <p key={idx} className="text-[#79566E] dark:text-[#E3B29D] flex items-center gap-1.5">
                              <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                              {m.reason || (m as any).message}
                            </p>
                          ))}
                        </div>
                      )}

                      <div className="flex flex-wrap items-center gap-3">
                        <Button
                          variant={recSaved ? 'outline' : 'primary'}
                          size="sm"
                          disabled={recSaved || isSavingRec}
                          onClick={handleSaveVaultOutfit}
                          className={recSaved ? '' : 'bg-[#57343F] hover:bg-[#462932] text-[#F5F1E8]'}
                          icon={recSaved ? <Check className="w-3.5 h-3.5" /> : <Bookmark className="w-3.5 h-3.5" />}
                        >
                          {recSaved ? 'Saved to Collection' : isSavingRec ? 'Saving...' : 'Save Outfit'}
                        </Button>
                        {vaultRec.status === 'partial_outfit' && (
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => navigate('/shopping-discovery')}
                            icon={<ArrowUpRight className="w-3.5 h-3.5" />}
                          >
                            Find Missing Piece
                          </Button>
                        )}
                      </div>
                    </motion.div>
                  ) : vaultRec && vaultRec.status === 'no_items' ? (
                    <motion.div
                      key="vault-rec-empty"
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      className="rounded-[4px] bg-[#F5F1E8] dark:bg-[#1F2421] p-6 text-center space-y-3"
                    >
                      <p className="text-sm font-medium text-[#232923] dark:text-[#F5F1E8]">
                        {vaultRec.empty_reason?.message || 'Your Occasion Vault needs matching pieces for this occasion.'}
                      </p>
                      <div className="flex flex-wrap items-center justify-center gap-2">
                        <Button variant="outline" size="sm" onClick={() => setAddModalOpen(true)}>
                          Add from Wardrobe
                        </Button>
                        <Button variant="primary" size="sm" onClick={() => navigate('/shopping-discovery')}>
                          Shopping Discovery
                        </Button>
                      </div>
                    </motion.div>
                  ) : (
                    <motion.div
                      key="vault-rec-idle"
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      className="h-full min-h-[260px] flex flex-col items-center justify-center text-center space-y-2 px-4"
                    >
                      <Sparkles className="w-6 h-6 text-[#57343F] dark:text-[#E3B29D]" />
                      <h3 className="text-base font-semibold text-[#232923] dark:text-[#F5F1E8]">
                        Ready when you are
                      </h3>
                      <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] max-w-sm">
                        Choose an occasion on the left and select <span className="font-semibold">Style Luxury Outfit</span> to assemble a look from your Occasion Vault.
                      </p>
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>
            </motion.section>
          )}
        </AnimatePresence>
      </div>

      {/* ==================================================================== */}
      {/* MODAL 1: ADD TO VAULT (Designate from Daily Rotation)                */}
      {/* ==================================================================== */}
      <Modal
        isOpen={addModalOpen}
        onClose={() => setAddModalOpen(false)}
        title="Add to Occasion Vault"
      >
        <div className="space-y-4">
          <p className="text-xs text-[#656A63] dark:text-[#A3ABA5]">
            Select garments from your Daily Rotation to protect as Luxury Clothing.
          </p>

          <div className="relative">
            <Search className="w-3.5 h-3.5 text-[#656A63] absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={addSearch}
              onChange={(e) => setAddSearch(e.target.value)}
              placeholder="Search your Daily Rotation..."
              className="w-full pl-8 pr-3 py-2 text-xs rounded-[3px] bg-[#F5F1E8] dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] text-[#232923] dark:text-[#F5F1E8] focus:outline-none focus:border-[#23483E]"
            />
          </div>

          {dailyRotationCandidates.length === 0 ? (
            <p className="text-xs text-center py-8 text-[#656A63] dark:text-[#A3ABA5]">
              No matching Daily Rotation garments available to add.
            </p>
          ) : (
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 max-h-[55vh] overflow-y-auto pr-1">
              {dailyRotationCandidates.map((cand) => {
                const catLabel = getGarmentCategoryLabel(cand.category);
                const busy = addingId === cand.id;
                return (
                  <button
                    key={cand.id}
                    type="button"
                    disabled={Boolean(addingId)}
                    onClick={() => handleAddToVault(cand)}
                    className="group text-left rounded-[3px] bg-[#F5F1E8] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] hover:border-[#23483E] overflow-hidden transition-colors cursor-pointer"
                  >
                    <div className="aspect-[3/4] bg-[#EDE7DA] dark:bg-[#171A18] overflow-hidden">
                      <img
                        src={resolveImageUrl(cand.image)}
                        alt={catLabel}
                        loading="lazy"
                        className="w-full h-full object-contain p-2 transition-transform duration-200 group-hover:scale-105"
                        onError={(e) => {
                          (e.currentTarget as HTMLImageElement).src = FALLBACK_POST_IMAGE;
                        }}
                      />
                    </div>
                    <div className="p-2 flex items-center justify-between gap-1 bg-white dark:bg-[#1F2421]">
                      <span className="text-xs font-medium text-[#232923] dark:text-[#F5F1E8] truncate">
                        {catLabel}
                      </span>
                      <span className="text-[11px] font-semibold text-[#23483E] dark:text-[#EBD386] shrink-0">
                        {busy ? '...' : '+ Add'}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </Modal>

      {/* ==================================================================== */}
      {/* MODAL 2: GARMENT DETAIL DRAWER / MODAL                               */}
      {/* ==================================================================== */}
      <Modal
        isOpen={Boolean(detailItem)}
        onClose={() => setDetailItem(null)}
        title={detailItem ? getGarmentCategoryLabel(detailItem.category) : 'Garment Details'}
      >
        {detailItem && (
          <div className="space-y-4">
            <div className="aspect-[4/3] rounded-[4px] bg-[#F5F1E8] dark:bg-[#171A18] overflow-hidden border border-[#DDD8CC] dark:border-[#343B36]">
              <img
                src={resolveImageUrl(detailItem.image)}
                alt={getGarmentCategoryLabel(detailItem.category)}
                className="w-full h-full object-contain p-3"
                onError={(e) => {
                  (e.currentTarget as HTMLImageElement).src = FALLBACK_POST_IMAGE;
                }}
              />
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="p-3 rounded-[3px] bg-[#F5F1E8] dark:bg-[#171A18]">
                <span className="block text-[#656A63] dark:text-[#A3ABA5]">Color</span>
                <span className="font-semibold text-[#232923] dark:text-[#F5F1E8]">
                  {detailItem.color || 'Not specified'}
                </span>
              </div>
              <div className="p-3 rounded-[3px] bg-[#F5F1E8] dark:bg-[#171A18]">
                <span className="block text-[#656A63] dark:text-[#A3ABA5]">Care</span>
                <span className="font-semibold text-[#232923] dark:text-[#F5F1E8] capitalize">
                  {(detailItem.careType || detailItem.care_type || 'standard').replace(/_/g, ' ')}
                </span>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 pt-2">
              <Button
                variant="primary"
                size="sm"
                onClick={() => handleToggleReserve(detailItem)}
                className="bg-[#57343F] hover:bg-[#462932] text-[#F5F1E8]"
                icon={(detailItem.reservedStatus || detailItem.reserved_status) === 'reserved' ? <Unlock className="w-3.5 h-3.5" /> : <Lock className="w-3.5 h-3.5" />}
              >
                {(detailItem.reservedStatus || detailItem.reserved_status) === 'reserved' ? 'Release Reservation' : 'Reserve Piece'}
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => navigate(`/wardrobe/${detailItem.id}`)}
                icon={<ArrowUpRight className="w-3.5 h-3.5" />}
              >
                Edit Details
              </Button>
              <button
                type="button"
                onClick={() => handleMoveToDailyRotation(detailItem)}
                className="ml-auto text-xs font-medium text-[#656A63] hover:text-[#B44D4D] cursor-pointer inline-flex items-center gap-1"
              >
                <X className="w-3.5 h-3.5" />
                Move to Daily Rotation
              </button>
            </div>
          </div>
        )}
      </Modal>
    </AppShell>
  );
};
