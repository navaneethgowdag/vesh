import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Shield,
  Sparkles,
  Calendar,
  AlertTriangle,
  CheckCircle2,
  DollarSign,
  TrendingDown,
  Layers,
  Settings,
  Lock,
  Unlock,
  Plus,
  RefreshCw,
  Clock,
  Shirt,
  Info,
  X,
  Check,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { WardrobeLoader } from '../components/ui/LuxuryPageLoader';
import { Button } from '../components/ui/Button';
import { Modal } from '../components/ui/Modal';
import { OutfitComposition, OutfitPieceItem } from '../components/outfit/OutfitComposition';
import { useApp } from '../context/AppContext';
import {
  ClothingItem,
  VaultAnalyticsResponse,
  VaultEventPrepResponse,
  VaultSettingsUpdate,
  CalendarEvent,
  Recommendation,
} from '../types';
import { api, apiCache } from '../services/api';
import { formatGarmentName, getGarmentCategoryLabel } from '../utils/garmentName';
import {
  CANONICAL_OCCASION_GROUPS,
  EVENT_ATTENDEE_ROLES,
  CARE_TYPE_OPTIONS,
  WEAR_TIER_OPTIONS,
  WARDROBE_COLLECTION_GROUPS,
} from '../constants/occasions';
import { resolveImageUrl, FALLBACK_POST_IMAGE } from '../utils/imageUrl';

type VaultTab = 'all' | 'luxury_special' | 'elevated' | 'reserved';

export const OccasionVault: React.FC = () => {
  const { showToast, refreshData } = useApp();
  const navigate = useNavigate();

  // State
  const [activeTab, setActiveTab] = useState<VaultTab>('all');
  const [vaultItems, setVaultItems] = useState<ClothingItem[]>([]);
  const [analytics, setAnalytics] = useState<VaultAnalyticsResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false);

  // Event Prep State
  const [prepOccasion, setPrepOccasion] = useState<string>('Wedding');
  const [prepRole, setPrepRole] = useState<string>('guest');
  const [prepEventName, setPrepEventName] = useState<string>('Summer Wedding');
  const [prepDate, setPrepDate] = useState<string>(
    new Date(Date.now() + 7 * 86400000).toISOString().split('T')[0]
  );
  const [isPrepping, setIsPrepping] = useState<boolean>(false);
  const [prepResult, setPrepResult] = useState<VaultEventPrepResponse | null>(null);
  const [upcomingEvents, setUpcomingEvents] = useState<CalendarEvent[]>([]);

  // Item Edit Modal State
  const [selectedItem, setSelectedItem] = useState<ClothingItem | null>(null);
  const [editModalOpen, setEditModalOpen] = useState<boolean>(false);
  const [isSavingSettings, setIsSavingSettings] = useState<boolean>(false);

  // Form Fields for Item Edit Modal
  const [editWearTier, setEditWearTier] = useState<'daily' | 'elevated' | 'luxury_special'>('luxury_special');
  const [editIsLuxury, setEditIsLuxury] = useState<boolean>(true);
  const [editPrice, setEditPrice] = useState<string>('');
  const [editDate, setEditDate] = useState<string>('');
  const [editCareType, setEditCareType] = useState<'machine_wash' | 'hand_wash' | 'dry_clean_only' | 'delicate'>('dry_clean_only');
  const [editRestriction, setEditRestriction] = useState<'none' | 'special_occasions_only' | 'custom_occasions_only'>('special_occasions_only');
  const [editWardrobeGroups, setEditWardrobeGroups] = useState<string[]>(['luxury_special']);
  const [editNotes, setEditNotes] = useState<string>('');

  // Style for an Occasion (Luxury Vault exclusive recommendations)
  const [vaultOccasionOptions, setVaultOccasionOptions] = useState<
    {
      occasion: string;
      label: string;
      status: 'available' | 'limited' | 'insufficient';
      missing_category?: string | null;
      message?: string | null;
    }[]
  >([]);
  const [selectedVaultOccasion, setSelectedVaultOccasion] = useState<string>('Wedding');
  const [vaultRec, setVaultRec] = useState<Recommendation | null>(null);
  const [vaultRecLoading, setVaultRecLoading] = useState<boolean>(false);
  const [vaultRecSaved, setVaultRecSaved] = useState<boolean>(false);

  // Fetch Vault Data
  const fetchVaultData = useCallback(async () => {
    try {
      const [items, stats, avail] = await Promise.all([
        api.vault.getItems(),
        api.vault.getAnalytics().catch(() => null),
        api.recommendations.getOccasionAvailability('luxury_vault').catch(() => null),
      ]);
      setVaultItems(items);
      if (stats) setAnalytics(stats);
      if (avail?.occasions?.length) {
        setVaultOccasionOptions(avail.occasions);
        const firstReady = avail.occasions.find((o) => o.status !== 'insufficient');
        if (firstReady) setSelectedVaultOccasion(firstReady.occasion);
      }
    } catch (err: any) {
      showToast(err.message || 'Could not load Occasion Vault', 'info');
    } finally {
      setIsLoading(false);
      setIsRefreshing(false);
    }
  }, [showToast]);

  const handleStyleVaultOccasion = async () => {
    if (vaultRecLoading) return;
    setVaultRecLoading(true);
    setVaultRecSaved(false);
    try {
      const recs = await api.recommendations.generate({
        limit: 1,
        recommendationMode: 'occasion',
        occasion: selectedVaultOccasion,
        wardrobeGroup: 'luxury_vault',
        includeLuxury: true,
        forceRegenerate: true,
      });
      setVaultRec(recs?.[0] || null);
    } catch {
      showToast("Couldn't style an outfit from your Occasion Vault right now.", 'info');
    } finally {
      setVaultRecLoading(false);
    }
  };

  const handleSaveVaultRec = async () => {
    if (!vaultRec || vaultRecSaved) return;
    try {
      await api.recommendations.sendFeedback(vaultRec.id, 'save', 'saved_outfit');
      setVaultRecSaved(true);
      apiCache.invalidate('outfits');
      apiCache.invalidate('saved');
      showToast('Luxury outfit saved to your collection.', 'success');
    } catch {
      showToast("Couldn't save this outfit right now.", 'info');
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

  useEffect(() => {
    fetchVaultData();
  }, [fetchVaultData]);

  // Load upcoming events quietly
  useEffect(() => {
    const todayStr = new Date().toISOString().split('T')[0];
    const endStr = new Date(Date.now() + 30 * 86400000).toISOString().split('T')[0];
    api.calendar
      .listEvents(todayStr, endStr)
      .then((events) => {
        setUpcomingEvents(events);
        if (events.length > 0) {
          const first = events[0];
          setPrepEventName(first.title || 'Special Occasion');
          if (first.occasion) setPrepOccasion(first.occasion);
          if (first.eventDate) setPrepDate(first.eventDate);
        }
      })
      .catch(() => {});
  }, []);

  // Filtered items by active tab
  const filteredItems = useMemo(() => {
    return vaultItems.filter((item) => {
      if (activeTab === 'luxury_special') {
        return item.wearTier === 'luxury_special' || item.wear_tier === 'luxury_special' || item.isLuxury || item.is_luxury;
      }
      if (activeTab === 'elevated') {
        return item.wearTier === 'elevated' || item.wear_tier === 'elevated';
      }
      if (activeTab === 'reserved') {
        const st = item.reservedStatus || item.reserved_status;
        return st === 'reserved';
      }
      return true;
    });
  }, [vaultItems, activeTab]);

  // Toggle Reservation
  const handleToggleReserve = async (item: ClothingItem) => {
    const isCurrentlyReserved = (item.reservedStatus || item.reserved_status) === 'reserved';
    const nextReserved = !isCurrentlyReserved;
    try {
      await api.vault.toggleReserve(item.id, {
        reserved: nextReserved,
        reserved_date: nextReserved ? new Date().toISOString().split('T')[0] : undefined,
      });
      showToast(
        nextReserved ? `"${item.name}" reserved for upcoming occasions` : `"${item.name}" is now available`,
        'success'
      );
      // Local state update
      setVaultItems((prev) =>
        prev.map((i) =>
          i.id === item.id
            ? {
                ...i,
                reservedStatus: nextReserved ? 'reserved' : 'available',
                reserved_status: nextReserved ? 'reserved' : 'available',
              }
            : i
        )
      );
      if (analytics) {
        setAnalytics({
          ...analytics,
          reserved_items_count: Math.max(0, analytics.reserved_items_count + (nextReserved ? 1 : -1)),
        });
      }
    } catch (err: any) {
      showToast(err.message || 'Failed to update reservation', 'info');
    }
  };

  // Open Edit Modal
  const openEditModal = (item: ClothingItem) => {
    setSelectedItem(item);
    setEditWearTier((item.wearTier || item.wear_tier || 'luxury_special') as any);
    setEditIsLuxury(item.isLuxury ?? item.is_luxury ?? true);
    setEditPrice(item.purchasePrice !== undefined ? String(item.purchasePrice) : item.purchase_price !== undefined ? String(item.purchase_price) : '');
    setEditDate(item.purchaseDate || item.purchase_date || '');
    setEditCareType((item.careType || item.care_type || 'dry_clean_only') as any);
    setEditRestriction((item.specialUseRestriction || item.special_use_restriction || 'special_occasions_only') as any);
    setEditWardrobeGroups(item.wardrobeGroups || item.wardrobe_groups || ['luxury_special']);
    setEditNotes(item.notes || '');
    setEditModalOpen(true);
  };

  // Save Settings Modal
  const handleSaveSettings = async () => {
    if (!selectedItem) return;
    setIsSavingSettings(true);
    try {
      const updates: VaultSettingsUpdate = {
        wear_tier: editWearTier,
        is_luxury: editIsLuxury,
        purchase_price: editPrice ? parseFloat(editPrice) : undefined,
        purchase_date: editDate || undefined,
        care_type: editCareType,
        special_use_restriction: editRestriction,
        wardrobe_groups: editWardrobeGroups,
        notes: editNotes.trim() || undefined,
      };

      const updatedItem = await api.vault.updateSettings(selectedItem.id, updates);
      showToast(`Updated vault settings for "${selectedItem.name}"`, 'success');

      setVaultItems((prev) =>
        prev.map((i) => (i.id === selectedItem.id ? { ...i, ...updatedItem } : i))
      );
      setEditModalOpen(false);
      fetchVaultData();
    } catch (err: any) {
      showToast(err.message || 'Failed to update item settings', 'info');
    } finally {
      setIsSavingSettings(false);
    }
  };

  // Run Event Preparation Check
  const handleRunEventPrep = async () => {
    setIsPrepping(true);
    try {
      const res = await api.vault.eventPrep({
        event_name: prepEventName.trim() || 'Special Occasion',
        occasion: prepOccasion,
        attendee_role: prepRole,
        event_date: prepDate,
      });
      setPrepResult(res);
      showToast(`Event readiness calculated for ${prepOccasion}!`, 'success');
    } catch (err: any) {
      showToast(err.message || 'Event preparation analysis failed', 'info');
    } finally {
      setIsPrepping(false);
    }
  };

  const handleRemoveFromVault = async (item: ClothingItem) => {
    try {
      await api.vault.updateSettings(item.id, {
        is_vault_item: false,
        is_luxury: false,
        wear_tier: 'daily',
        special_use_restriction: 'none',
      } as any);
      showToast('Removed from Occasion Vault.', 'success');
      setVaultItems((prev) => prev.filter((i) => i.id !== item.id));
      refreshData();
    } catch (err: any) {
      showToast(err.message || 'Could not update vault membership', 'info');
    }
  };

  const toggleGroupSelection = (grp: string) => {
    setEditWardrobeGroups((prev) =>
      prev.includes(grp) ? prev.filter((g) => g !== grp) : [...prev, grp]
    );
  };

  return (
    <AppShell showRightSidebar={true}>
      <div className="max-w-5xl mx-auto space-y-8 pb-16 select-none">
        {/* Header Banner — Deep Forest Green + Muted Plum + Warm Cream */}
        <div className="relative rounded-[4px] p-6 sm:p-8 bg-gradient-to-br from-[#23483E] via-[#23483E] to-[#3B2E38] text-[#F5F1E8] overflow-hidden border border-[#23483E] dark:border-[#343B36]">
          <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-6">
            <div className="space-y-2 max-w-xl">
              <span className="inline-block px-2.5 py-0.5 rounded-[2px] bg-[#79566E] text-[#F5F1E8] text-xs font-medium">
                Protected Collection
              </span>
              <h1 className="text-3xl sm:text-4xl font-semibold tracking-tight font-sans text-[#F5F1E8]">
                Occasion Vault
              </h1>
              <p className="text-[#F5F1E8]/85 text-sm leading-relaxed font-sans">
                Premium and special-occasion garments protected from everyday outfit rotations.
              </p>
            </div>

            <div className="flex items-center gap-3 shrink-0">
              <Button
                variant="primary"
                size="sm"
                className="bg-[#EBD386] hover:bg-[#DFC36B] text-[#232923] rounded-[3px] text-xs font-semibold"
                onClick={() => navigate('/wardrobe')}
                icon={<Plus className="w-3.5 h-3.5" />}
              >
                Designate from Wardrobe
              </Button>
            </div>
          </div>

          {/* Quick Metrics */}
          {analytics && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-6 pt-6 border-t border-white/10 text-xs">
              <div className="bg-white/8 p-3.5 rounded-[2px] border border-white/10">
                <span className="text-[#DDD8CC] block text-[11px] font-sans">Vault Pieces</span>
                <span className="text-2xl font-light font-serif text-[#F5F1E8] mt-0.5 block">
                  {vaultItems.length}
                </span>
              </div>
              <div className="bg-white/8 p-3.5 rounded-[2px] border border-white/10">
                <span className="text-[#DDD8CC] block text-[11px] font-sans">Reserved</span>
                <span className="text-2xl font-light font-serif text-[#EBD386] mt-0.5 block">
                  {(analytics.reserved_items_count ?? (analytics as any).reserved_count ?? 0)}
                </span>
              </div>
              <div className="bg-white/8 p-3.5 rounded-[2px] border border-white/10">
                <span className="text-[#DDD8CC] block text-[11px] font-sans">Valuation</span>
                <span className="text-2xl font-light font-serif text-[#F5F1E8] mt-0.5 block">
                  ${Math.round(Number(analytics.total_valuation ?? (analytics as any).total_vault_valuation ?? 0)).toLocaleString()}
                </span>
              </div>
              <div className="bg-white/8 p-3.5 rounded-[2px] border border-white/10">
                <span className="text-[#DDD8CC] block text-[11px] font-sans">Avg. Cost / Wear</span>
                <span className="text-2xl font-light font-serif text-[#F5F1E8] mt-0.5 block">
                  ${Math.round(Number(analytics.average_cost_per_wear ?? 0))}
                </span>
              </div>
            </div>
          )}
        </div>

        {/* SECTION 1: Style for an Occasion (Luxury Clothing Exclusive) */}
        <div className="bg-[#F5F1E8] dark:bg-[#1F2421] rounded-[4px] p-6 border border-[#DDD8CC] dark:border-[#343B36] space-y-5">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#DDD8CC] dark:border-[#343B36] pb-4">
            <div>
              <h2 className="text-xl font-semibold text-[#232923] dark:text-[#F5F1E8]">
                Style for an Occasion
              </h2>
              <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] mt-0.5">
                Recommendations built exclusively from your Luxury Clothing collection.
              </p>
            </div>
            <Button
              variant="primary"
              size="sm"
              disabled={vaultRecLoading || vaultItems.length === 0}
              onClick={handleStyleVaultOccasion}
              className="bg-[#23483E] hover:bg-[#1A362E] text-[#F5F1E8] shrink-0"
              icon={<Sparkles className={`w-3.5 h-3.5 ${vaultRecLoading ? 'animate-spin' : ''}`} />}
            >
              {vaultRecLoading ? 'Styling...' : 'Style Luxury Outfit'}
            </Button>
          </div>

          {vaultItems.length === 0 ? (
            <p className="text-xs text-[#656A63] dark:text-[#A3ABA5]">
              Add Luxury Clothing pieces from your wardrobe to unlock occasion styling here.
            </p>
          ) : (
            <>
              <div className="flex flex-wrap gap-2">
                {(vaultOccasionOptions.length > 0
                  ? vaultOccasionOptions
                  : [
                      { occasion: 'Wedding', label: 'Wedding', status: 'available' as const },
                      { occasion: 'Festival & Cultural', label: 'Festival', status: 'available' as const },
                      { occasion: 'Formal Event', label: 'Formal', status: 'available' as const },
                      { occasion: 'Party & Night Out', label: 'Party', status: 'available' as const },
                    ]
                ).map((occ) => {
                  const active = selectedVaultOccasion === occ.occasion;
                  const insufficient = occ.status === 'insufficient';
                  return (
                    <button
                      key={occ.occasion}
                      type="button"
                      onClick={() => setSelectedVaultOccasion(occ.occasion)}
                      className={`px-3 py-1.5 rounded-[3px] text-xs font-medium border transition-colors cursor-pointer ${
                        active
                          ? 'bg-[#79566E] text-[#F5F1E8] border-[#79566E]'
                          : insufficient
                            ? 'bg-white/60 dark:bg-[#171A18] text-[#656A63] border-[#DDD8CC] dark:border-[#343B36] opacity-75'
                            : 'bg-white dark:bg-[#171A18] text-[#232923] dark:text-[#F5F1E8] border-[#DDD8CC] dark:border-[#343B36] hover:border-[#79566E]'
                      }`}
                    >
                      {occ.label}
                    </button>
                  );
                })}
              </div>

              {(() => {
                const activeMeta = vaultOccasionOptions.find((o) => o.occasion === selectedVaultOccasion);
                if (activeMeta?.status === 'insufficient') {
                  return (
                    <div className="p-4 rounded-[3px] bg-white dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                      <p className="text-xs text-[#232923] dark:text-[#F5F1E8]">
                        {activeMeta.message || `Your Occasion Vault needs matching pieces for ${activeMeta.label}.`}
                      </p>
                      <Button variant="outline" size="sm" onClick={() => navigate('/shopping-discovery')}>
                        Browse Shopping Discovery
                      </Button>
                    </div>
                  );
                }
                return null;
              })()}

              {vaultRec && vaultRecPieces.length > 0 && (
                <div className="space-y-4 pt-2">
                  {vaultRec.status === 'partial_outfit' && (
                    <span className="inline-block px-2.5 py-1 rounded-[2px] bg-[#EBD386] text-[#232923] text-xs font-semibold">
                      Partial Outfit — Incomplete Combination
                    </span>
                  )}
                  <OutfitComposition pieces={vaultRecPieces} />
                  <div className="flex flex-wrap items-center gap-3">
                    <Button
                      variant={vaultRecSaved ? 'outline' : 'primary'}
                      size="sm"
                      disabled={vaultRecSaved}
                      onClick={handleSaveVaultRec}
                      className={vaultRecSaved ? '' : 'bg-[#79566E] hover:bg-[#65465B] text-[#F5F1E8]'}
                    >
                      {vaultRecSaved ? 'Saved to Collection' : 'Save Outfit'}
                    </Button>
                  </div>
                </div>
              )}

              {vaultRec && vaultRec.status === 'no_items' && (
                <div className="p-4 rounded-[3px] bg-white dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <p className="text-xs text-[#232923] dark:text-[#F5F1E8]">
                    {vaultRec.empty_reason?.message || 'Your Occasion Vault does not have enough matching pieces for a complete outfit.'}
                  </p>
                  <Button variant="outline" size="sm" onClick={() => navigate('/shopping-discovery')}>
                    Browse Shopping Discovery
                  </Button>
                </div>
              )}
            </>
          )}
        </div>

        {/* SECTION 2: Event Readiness Preparation Tool */}
        <div className="bg-white dark:bg-[#1F2421] rounded-[3px] p-6 border border-[#DDD8CC] dark:border-[#343B36] shadow-xs space-y-6">
          <div className="flex items-center justify-between border-b border-[#DDD8CC] dark:border-[#343B36] pb-4">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-[2px] bg-[#EFEAE0] dark:bg-[#262C28] text-[#23483E] dark:text-[#79A896] flex items-center justify-center border border-[#DDD8CC] dark:border-[#343B36]">
                <Sparkles className="w-5 h-5 text-[#23483E] dark:text-[#79A896]" />
              </div>
              <div>
                <h2 className="text-xl font-serif font-normal text-[#232923] dark:text-[#F5F1E8]">
                  Occasion Readiness & Event Preparation
                </h2>
                <p className="text-xs text-[#656A63] dark:text-[#DDD8CC] mt-0.5 font-sans">
                  Pre-flight check for upcoming weddings, galas, and celebrations with care reminders.
                </p>
              </div>
            </div>
          </div>

          {/* Form controls */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-xs">
            {/* Event Name */}
            <div>
              <label className="block font-semibold text-[#777C75] dark:text-[#A3ABA0] mb-1">
                Event Name
              </label>
              <input
                type="text"
                value={prepEventName}
                onChange={(e) => setPrepEventName(e.target.value)}
                placeholder="e.g. Maya & Arjun Wedding"
                className="w-full px-3.5 py-2.5 rounded-[2px] bg-[#F5F1E8] dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36] text-[#232923] dark:text-[#F5F1E8] focus:outline-none focus:border-[#23483E] dark:focus:border-[#79A896]"
              />
            </div>

            {/* Occasion Selection */}
            <div>
              <label className="block font-semibold text-[#777C75] dark:text-[#A3ABA0] mb-1">
                Occasion Type
              </label>
              <select
                value={prepOccasion}
                onChange={(e) => setPrepOccasion(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl bg-[#F5F1E8] dark:bg-[#242A25] border border-[#DDD8CC] dark:border-[#2D342F] text-[#232923] dark:text-[#F5F1E8] focus:outline-none focus:ring-1 focus:ring-[#727D69] cursor-pointer"
              >
                {CANONICAL_OCCASION_GROUPS.map((grp) => (
                  <optgroup key={grp.categoryKey} label={grp.name}>
                    {grp.occasions.map((occ) => (
                      <option key={occ.id} value={occ.name}>
                        {occ.name}
                      </option>
                    ))}
                  </optgroup>
                ))}
              </select>
            </div>

            {/* Attendee Role */}
            <div>
              <label className="block font-semibold text-[#777C75] dark:text-[#A3ABA0] mb-1">
                Your Role
              </label>
              <select
                value={prepRole}
                onChange={(e) => setPrepRole(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl bg-[#F5F1E8] dark:bg-[#242A25] border border-[#DDD8CC] dark:border-[#2D342F] text-[#232923] dark:text-[#F5F1E8] focus:outline-none focus:ring-1 focus:ring-[#727D69] cursor-pointer"
              >
                {EVENT_ATTENDEE_ROLES.map((r) => (
                  <option key={r.key} value={r.key}>
                    {r.name}
                  </option>
                ))}
              </select>
            </div>

            {/* Date */}
            <div>
              <label className="block font-semibold text-[#777C75] dark:text-[#A3ABA0] mb-1">
                Target Date
              </label>
              <input
                type="date"
                value={prepDate}
                onChange={(e) => setPrepDate(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl bg-[#F5F1E8] dark:bg-[#242A25] border border-[#DDD8CC] dark:border-[#2D342F] text-[#232923] dark:text-[#F5F1E8] focus:outline-none focus:ring-1 focus:ring-[#727D69] font-sans"
              />
            </div>
          </div>

          <div className="flex justify-end">
            <Button
              variant="primary"
              size="sm"
              onClick={handleRunEventPrep}
              disabled={isPrepping}
              className="bg-[#232923] text-[#F5F1E8] dark:bg-[#F5F1E8] dark:text-[#232923] font-bold shadow-xs cursor-pointer"
              icon={<Sparkles className={`w-3.5 h-3.5 ${isPrepping ? 'animate-spin' : ''}`} />}
            >
              {isPrepping ? 'Evaluating Wardrobe...' : 'Evaluate Event Readiness'}
            </Button>
          </div>

          {/* Prep Results Display */}
          {prepResult && (
            <div className="pt-4 border-t border-zinc-100 dark:border-zinc-800 space-y-4 animate-in fade-in duration-300">
              <div className="flex items-center justify-between p-4 rounded-2xl bg-zinc-50 dark:bg-zinc-800/60 border border-zinc-200/80 dark:border-zinc-700/80">
                <div className="flex items-center gap-3">
                  <div
                    className={`w-10 h-10 rounded-xl flex items-center justify-center font-bold text-sm ${
                      prepResult.readiness_score >= 80
                        ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'
                        : prepResult.readiness_score >= 50
                        ? 'bg-amber-500/10 text-amber-600 dark:text-amber-400'
                        : 'bg-rose-500/10 text-rose-600 dark:text-rose-400'
                    }`}
                  >
                    {prepResult.readiness_score}%
                  </div>
                  <div>
                    <h3 className="text-sm font-bold text-zinc-900 dark:text-zinc-100">
                      Readiness Status:{' '}
                      <span className="capitalize">{prepResult.status.replace('_', ' ')}</span>
                    </h3>
                    <p className="text-xs text-zinc-500 dark:text-zinc-400">
                      Evaluated for {prepResult.event_name} ({prepResult.occasion})
                    </p>
                  </div>
                </div>
              </div>

              {/* Care Reminders */}
              {prepResult.care_reminders && prepResult.care_reminders.length > 0 && (
                <div className="p-4 rounded-2xl bg-amber-50 dark:bg-amber-950/20 border border-amber-200 dark:border-amber-800/40 space-y-2">
                  <div className="flex items-center gap-2 text-amber-800 dark:text-amber-300 font-semibold text-xs">
                    <AlertTriangle className="w-4 h-4 shrink-0" />
                    <span>Garment Care & Dry Cleaning Reminders</span>
                  </div>
                  <ul className="space-y-1.5 text-xs text-amber-900 dark:text-amber-200 pl-6 list-disc">
                    {prepResult.care_reminders.map((care: any, idx) => {
                      const isObj = typeof care === 'object' && care !== null;
                      const name = isObj ? care.item_name : '';
                      const action = isObj ? care.action : String(care);
                      const careType = isObj && care.care_type && care.care_type !== 'care_instruction' ? ` (${care.care_type.replace('_', ' ')})` : '';
                      return (
                        <li key={idx}>
                          {name && <span className="font-semibold">{name}: </span>}
                          {action}{careType}
                        </li>
                      );
                    })}
                  </ul>
                </div>
              )}

              {/* Missing Components */}
              {prepResult.missing_components && prepResult.missing_components.length > 0 && (
                <div className="p-4 rounded-2xl bg-rose-50 dark:bg-rose-950/20 border border-rose-200 dark:border-rose-800/40 space-y-2">
                  <div className="flex items-center gap-2 text-rose-800 dark:text-rose-300 font-semibold text-xs">
                    <AlertTriangle className="w-4 h-4 shrink-0" />
                    <span>Missing Wardrobe Elements for this Occasion</span>
                  </div>
                  <ul className="space-y-1.5 text-xs text-rose-900 dark:text-rose-200 pl-6 list-disc">
                    {prepResult.missing_components.map((comp, idx) => (
                      <li key={idx}>
                        <span className="font-semibold uppercase tracking-wider text-[11px]">{comp.slot}</span>: {comp.reason}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Recommended Combinations */}
              {prepResult.recommended_combinations && prepResult.recommended_combinations.length > 0 && (
                <div className="space-y-3 pt-2">
                  <h4 className="text-xs font-bold text-zinc-800 dark:text-zinc-200 uppercase tracking-wider">
                    Curated Vault Combinations
                  </h4>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    {prepResult.recommended_combinations.map((comb: any, cIdx) => {
                      const pieces: any[] = comb.pieces || comb.items || [];
                      const styleDesc = comb.style_notes || comb.style || 'Curated Styling';
                      return (
                        <div
                          key={cIdx}
                          className="p-4 rounded-[3px] bg-[#EFEAE0] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] space-y-3"
                        >
                          <p className="text-xs text-[#232923]/80 dark:text-[#F5F1E8]/80 font-serif italic">
                            &ldquo;{styleDesc}&rdquo;
                          </p>
                          <div className="flex items-center gap-2 overflow-x-auto pb-1">
                            {pieces.map((p) => (
                              <div
                                key={p.id}
                                className="w-16 h-20 rounded-[2px] overflow-hidden bg-[#EFEAE0] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] shrink-0 relative group"
                              >
                                <img
                                  src={resolveImageUrl(p.image || p.image_url)}
                                  alt={p.name}
                                  className="w-full h-full object-cover"
                                  onError={(e) => {
                                    (e.target as HTMLImageElement).src = FALLBACK_POST_IMAGE;
                                  }}
                                />
                                <div className="absolute inset-0 bg-[#232923]/70 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center p-1 text-[9px] text-[#F5F1E8] text-center font-sans uppercase tracking-[0.08em]">
                                  {p.name}
                                </div>
                              </div>
                            ))}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        {/* SECTION 2: Vault Garments & Filtering */}
        <div className="space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            {/* Filter Tabs */}
            <div className="flex items-center gap-1.5 p-1 rounded-[2px] bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] text-xs overflow-x-auto hide-scrollbar">
              <button
                type="button"
                onClick={() => setActiveTab('all')}
                className={`px-3.5 py-1.5 rounded-[2px] font-sans uppercase tracking-[0.14em] text-[10px] transition-all cursor-pointer shrink-0 ${
                  activeTab === 'all'
                    ? 'bg-[#232923] text-[#F5F1E8] dark:bg-[#F5F1E8] dark:text-[#232923] font-semibold'
                    : 'text-[#656A63] hover:text-[#232923] dark:hover:text-[#F5F1E8]'
                }`}
              >
                All Vault Items ({vaultItems.length})
              </button>
              <button
                type="button"
                onClick={() => setActiveTab('luxury_special')}
                className={`px-3.5 py-1.5 rounded-[2px] font-sans uppercase tracking-[0.14em] text-[10px] transition-all cursor-pointer shrink-0 ${
                  activeTab === 'luxury_special'
                    ? 'bg-[#232923] text-[#F5F1E8] dark:bg-[#F5F1E8] dark:text-[#232923] font-semibold'
                    : 'text-[#656A63] hover:text-[#232923] dark:hover:text-[#F5F1E8]'
                }`}
              >
                Luxury & Special
              </button>
              <button
                type="button"
                onClick={() => setActiveTab('elevated')}
                className={`px-3.5 py-1.5 rounded-[2px] font-sans uppercase tracking-[0.14em] text-[10px] transition-all cursor-pointer shrink-0 ${
                  activeTab === 'elevated'
                    ? 'bg-[#232923] text-[#F5F1E8] dark:bg-[#F5F1E8] dark:text-[#232923] font-semibold'
                    : 'text-[#656A63] hover:text-[#232923] dark:hover:text-[#F5F1E8]'
                }`}
              >
                Elevated Wear
              </button>
              <button
                type="button"
                onClick={() => setActiveTab('reserved')}
                className={`px-3.5 py-1.5 rounded-[2px] font-sans uppercase tracking-[0.14em] text-[10px] transition-all cursor-pointer shrink-0 ${
                  activeTab === 'reserved'
                    ? 'bg-[#232923] text-[#F5F1E8] dark:bg-[#F5F1E8] dark:text-[#232923] font-semibold'
                    : 'text-[#656A63] hover:text-[#232923] dark:hover:text-[#F5F1E8]'
                }`}
              >
                Reserved Garments
              </button>
            </div>
          </div>

          {/* Grid of Garments */}
          {isLoading ? (
            <WardrobeLoader
              title="Loading Occasion Vault"
              subtitle="Gathering reserved and special-occasion garments."
            />
          ) : filteredItems.length === 0 ? (
            <div className="text-center py-20 px-6 bg-[#F5F1E8] dark:bg-[#1F2421] rounded-[4px] border border-[#DDD8CC] dark:border-[#343B36] max-w-md mx-auto space-y-3">
              <div className="w-12 h-12 rounded-[3px] bg-[#79566E]/15 text-[#79566E] dark:text-[#E3B29D] flex items-center justify-center mx-auto">
                <Shield className="w-5 h-5" />
              </div>
              <h3 className="text-lg font-sans font-semibold text-[#232923] dark:text-[#F5F1E8]">
                Your Occasion Vault is empty.
              </h3>
              <p className="text-sm text-[#656A63] dark:text-[#A3ABA5]">
                Keep your premium and special-occasion pieces here.
              </p>
              <Button
                variant="primary"
                size="sm"
                onClick={() => navigate('/wardrobe')}
                icon={<Shirt className="w-3.5 h-3.5" />}
                className="bg-[#23483E] text-[#F5F1E8] rounded-[3px] text-xs font-medium"
              >
                Browse My Wardrobe
              </Button>
            </div>
          ) : (
            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-4">
              {filteredItems.map((item) => {
                const isReserved = (item.reservedStatus || item.reserved_status) === 'reserved';
                const catLabel = getGarmentCategoryLabel(item.category);
                const cpw = item.costPerWear ?? item.cost_per_wear;
                const price = item.purchasePrice ?? item.purchase_price;

                return (
                  <div
                    key={item.id}
                    className="group relative rounded-[4px] bg-[#F5F1E8] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] overflow-hidden flex flex-col justify-between transition-colors hover:border-[#79566E] duration-200"
                  >
                    {/* Image Thumbnail */}
                    <div className="relative aspect-[3/4] bg-[#EDE7DA] dark:bg-[#1A1E1B] overflow-hidden">
                      <img
                        src={resolveImageUrl(item.image)}
                        alt={catLabel}
                        loading="lazy"
                        decoding="async"
                        className="w-full h-full object-cover transition-transform group-hover:scale-[1.03] duration-300 ease-out"
                        onError={(e) => {
                          (e.target as HTMLImageElement).src = FALLBACK_POST_IMAGE;
                        }}
                      />

                      {/* Reserved Status Overlay */}
                      <div className="absolute top-2.5 right-2.5">
                        {isReserved ? (
                          <span className="px-2 py-0.5 rounded-[2px] bg-[#79566E] text-[#F5F1E8] font-sans font-medium text-[10px] flex items-center gap-1">
                            <Lock className="w-2.5 h-2.5" />
                            Reserved
                          </span>
                        ) : (
                          <span className="px-2 py-0.5 rounded-[2px] bg-[#23483E] text-[#F5F1E8] font-sans font-medium text-[10px]">
                            Protected
                          </span>
                        )}
                      </div>
                    </div>

                    {/* Garment Details */}
                    <div className="p-3.5 space-y-2.5 flex-1 flex flex-col justify-between bg-white dark:bg-[#1F2421]">
                      <div>
                        <h4 className="text-sm font-semibold text-[#232923] dark:text-[#F5F1E8] truncate">
                          {catLabel}
                        </h4>
                        {item.brand && (
                          <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] truncate">
                            {item.brand}
                          </p>
                        )}
                      </div>

                      {/* Valuation / Cost Per Wear stats */}
                      {(price || cpw) && (
                        <div className="pt-2 border-t border-[#DDD8CC] dark:border-[#343B36] flex items-center justify-between text-xs">
                          <div>
                            <span className="text-[#656A63] block text-[10px]">Price</span>
                            <span className="font-semibold text-[#232923] dark:text-[#F5F1E8]">
                              {price ? `$${price}` : '—'}
                            </span>
                          </div>
                          <div className="text-right">
                            <span className="text-[#656A63] block text-[10px]">Cost / Wear</span>
                            <span className="font-semibold text-[#232923] dark:text-[#F5F1E8]">
                              {cpw ? `$${Math.round(cpw)}` : '—'}
                            </span>
                          </div>
                        </div>
                      )}

                      {/* Actions */}
                      <div className="flex items-center gap-1.5 pt-1">
                        <button
                          type="button"
                          onClick={() => handleToggleReserve(item)}
                          className={`flex-1 py-1.5 px-2 rounded-[2px] text-[11px] font-medium transition-colors flex items-center justify-center gap-1 cursor-pointer ${
                            isReserved
                              ? 'bg-[#79566E]/15 text-[#79566E] dark:text-[#E3B29D] hover:bg-[#79566E]/25 border border-[#79566E]/30'
                              : 'bg-[#F5F1E8] dark:bg-[#262C28] text-[#232923] dark:text-[#F5F1E8] border border-[#DDD8CC] dark:border-[#343B36] hover:border-[#23483E]'
                          }`}
                        >
                          {isReserved ? (
                            <>
                              <Unlock className="w-3 h-3" /> Release
                            </>
                          ) : (
                            <>
                              <Lock className="w-3 h-3" /> Reserve
                            </>
                          )}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleRemoveFromVault(item)}
                          title="Remove from Occasion Vault"
                          className="p-1.5 rounded-[2px] border border-[#DDD8CC] dark:border-[#343B36] text-[#656A63] hover:text-[#B44D4D] hover:border-[#B44D4D] transition-colors cursor-pointer"
                        >
                          <X className="w-3.5 h-3.5" />
                        </button>

                        <button
                          type="button"
                          onClick={() => openEditModal(item)}
                          className="p-1.5 rounded-[2px] bg-[#EFEAE0] dark:bg-[#262C28] text-[#656A63] hover:text-[#232923] dark:hover:text-[#F5F1E8] border border-[#DDD8CC] dark:border-[#343B36] cursor-pointer"
                          title="Edit Vault Settings"
                        >
                          <Settings className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* MODAL: Edit Garment Vault Settings */}
        <Modal
          isOpen={editModalOpen}
          onClose={() => setEditModalOpen(false)}
          title={`Vault Settings: ${selectedItem?.name || 'Garment'}`}
        >
          {selectedItem && (
            <div className="space-y-4 text-xs text-[#232923] dark:text-[#F5F1E8]">
              {/* Wear Tier */}
              <div>
                <label className="block font-sans uppercase tracking-[0.14em] text-[10px] text-[#656A63] mb-1.5">
                  Wear Tier & Protection Level
                </label>
                <div className="grid grid-cols-3 gap-2">
                  {WEAR_TIER_OPTIONS.map((tier) => (
                    <button
                      key={tier.key}
                      type="button"
                      onClick={() => setEditWearTier(tier.key as any)}
                      className={`p-2.5 rounded-[2px] border text-left cursor-pointer transition-all ${
                        editWearTier === tier.key
                          ? 'border-[#23483E] bg-[#23483E]/10 text-[#23483E] dark:text-[#79A896]'
                          : 'border-[#DDD8CC] dark:border-[#343B36] bg-[#EFEAE0] dark:bg-[#1F2421] hover:border-[#23483E]'
                      }`}
                    >
                      <span className="block text-xs font-serif font-medium">{tier.label}</span>
                      <span className="text-[10px] text-[#656A63] dark:text-[#A3ABA0]">
                        {tier.description}
                      </span>
                    </button>
                  ))}
                </div>
              </div>

              {/* Luxury Flag Toggle */}
              <div className="flex items-center justify-between p-3 rounded-[2px] bg-[#EFEAE0] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36]">
                <div>
                  <span className="font-serif text-sm block text-[#232923] dark:text-[#F5F1E8]">
                    High-Value / Luxury Garment
                  </span>
                  <span className="text-[11px] text-[#656A63] dark:text-[#A3ABA0]">
                    Strictly isolates item from everyday casual recommendations.
                  </span>
                </div>
                <input
                  type="checkbox"
                  checked={editIsLuxury}
                  onChange={(e) => setEditIsLuxury(e.target.checked)}
                  className="w-4 h-4 accent-[#23483E] rounded-[2px] cursor-pointer"
                />
              </div>

              {/* Price and Date */}
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-sans uppercase tracking-[0.14em] text-[10px] text-[#656A63] mb-1">
                    Purchase Price ($)
                  </label>
                  <input
                    type="number"
                    value={editPrice}
                    onChange={(e) => setEditPrice(e.target.value)}
                    placeholder="e.g. 350"
                    className="w-full px-3 py-2 rounded-[2px] bg-[#EFEAE0] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] text-[#232923] dark:text-[#F5F1E8] focus:outline-none focus:border-[#23483E]"
                  />
                </div>
                <div>
                  <label className="block font-sans uppercase tracking-[0.14em] text-[10px] text-[#656A63] mb-1">
                    Purchase Date
                  </label>
                  <input
                    type="date"
                    value={editDate}
                    onChange={(e) => setEditDate(e.target.value)}
                    className="w-full px-3 py-2 rounded-[2px] bg-[#EFEAE0] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] text-[#232923] dark:text-[#F5F1E8] focus:outline-none focus:border-[#23483E]"
                  />
                </div>
              </div>

              {/* Care Instructions */}
              <div>
                <label className="block font-sans uppercase tracking-[0.14em] text-[10px] text-[#656A63] mb-1">
                  Care Type
                </label>
                <select
                  value={editCareType}
                  onChange={(e) => setEditCareType(e.target.value as any)}
                  className="w-full px-3 py-2 rounded-[2px] bg-[#EFEAE0] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] text-[#232923] dark:text-[#F5F1E8] focus:outline-none focus:border-[#23483E]"
                >
                  {CARE_TYPE_OPTIONS.map((c) => (
                    <option key={c.key} value={c.key}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </div>

              {/* Wardrobe Group Collections */}
              <div>
                <label className="block font-sans uppercase tracking-[0.14em] text-[10px] text-[#656A63] mb-1">
                  Wardrobe Collections
                </label>
                <div className="grid grid-cols-2 gap-2">
                  {WARDROBE_COLLECTION_GROUPS.map((grp) => {
                    const isChecked = editWardrobeGroups.includes(grp.key);
                    return (
                      <button
                        key={grp.key}
                        type="button"
                        onClick={() => toggleGroupSelection(grp.key)}
                        className={`p-2.5 rounded-[2px] border text-left cursor-pointer transition-all flex items-center justify-between ${
                          isChecked
                            ? 'border-[#23483E] bg-[#23483E]/10 text-[#23483E] dark:text-[#79A896]'
                            : 'border-[#DDD8CC] dark:border-[#343B36] bg-[#EFEAE0] dark:bg-[#1F2421] hover:border-[#23483E]'
                        }`}
                      >
                        <span className="text-xs font-sans">{grp.name}</span>
                        {isChecked && <Check className="w-3.5 h-3.5 text-[#23483E]" />}
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Special Restriction */}
              <div>
                <label className="block font-sans uppercase tracking-[0.14em] text-[10px] text-[#656A63] mb-1">
                  Usage Restriction
                </label>
                <select
                  value={editRestriction}
                  onChange={(e) => setEditRestriction(e.target.value as any)}
                  className="w-full px-3 py-2 rounded-[2px] bg-[#EFEAE0] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] text-[#232923] dark:text-[#F5F1E8] focus:outline-none focus:border-[#23483E]"
                >
                  <option value="none">No Restriction (Available anywhere)</option>
                  <option value="special_occasions_only">Special Occasions Only (Weddings/Galas)</option>
                  <option value="custom_occasions_only">Explicitly Chosen Occasions Only</option>
                </select>
              </div>

              {/* Notes */}
              <div>
                <label className="block font-sans uppercase tracking-[0.14em] text-[10px] text-[#656A63] mb-1">
                  Garment Preservation Notes
                </label>
                <textarea
                  value={editNotes}
                  onChange={(e) => setEditNotes(e.target.value)}
                  placeholder="e.g. Silk garment; store in garment bag with cedar blocks."
                  rows={2}
                  className="w-full px-3 py-2 rounded-[2px] bg-[#EFEAE0] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] text-[#232923] dark:text-[#F5F1E8] focus:outline-none focus:border-[#23483E] text-xs"
                />
              </div>

              {/* Action Buttons */}
              <div className="flex items-center justify-end gap-2 pt-2 border-t border-[#DDD8CC] dark:border-[#343B36]">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setEditModalOpen(false)}
                  disabled={isSavingSettings}
                  className="rounded-[2px] font-sans text-[10px] uppercase tracking-[0.14em]"
                >
                  Cancel
                </Button>
                <Button
                  variant="primary"
                  size="sm"
                  onClick={handleSaveSettings}
                  disabled={isSavingSettings}
                  className="bg-[#23483E] hover:bg-[#5C2F3A] text-white rounded-[2px] font-sans text-[10px] uppercase tracking-[0.14em]"
                  icon={<Check className="w-3.5 h-3.5" />}
                >
                  {isSavingSettings ? 'Saving...' : 'Save Vault Settings'}
                </Button>
              </div>
            </div>
          )}
        </Modal>
      </div>
    </AppShell>
  );
};
