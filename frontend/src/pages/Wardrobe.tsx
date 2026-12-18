import React, { useState, useMemo, useEffect, lazy, Suspense } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  Plus,
  Shirt,
  Search,
  ArrowUpDown,
  Layers,
  Clock,
  CheckCircle2,
  Check,
  AlertCircle,
  RefreshCw,
  Heart,
  Crown,
  Trash2,
  CheckSquare,
  X,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { EditorialPageHeader } from '../components/editorial/EditorialPageHeader';
import { GarmentSkeletonGrid } from '../components/ui/LuxuryPageLoader';
import { ClothingCard } from '../components/wardrobe/ClothingCard';
import { PendingReviewCard } from '../components/wardrobe/PendingReviewCard';
import { InlineBatchActivity } from '../components/wardrobe/InlineBatchActivity';
import { Button } from '../components/ui/Button';
import { PullToRefresh } from '../components/ui/PullToRefresh';
import { useApp } from '../context/AppContext';
import { ClothingItem } from '../types';
import { api } from '../services/api';

const ClothingReviewModal = lazy(() =>
  import('../components/wardrobe/ClothingReviewModal').then((m) => ({ default: m.ClothingReviewModal }))
);
const AddClothingModal = lazy(() =>
  import('../components/wardrobe/AddClothingModal').then((m) => ({ default: m.AddClothingModal }))
);
const BatchUploadModal = lazy(() =>
  import('../components/wardrobe/BatchUploadModal').then((m) => ({ default: m.BatchUploadModal }))
);

const CATEGORIES = [
  'All',
  'Tops & Shirts',
  'Bottoms & Jeans',
  'Indian Ethnic',
  'Dresses & Skirts',
  'Outerwear & Blazers',
  'Footwear',
  'Accessories',
] as const;

type CategoryFilter = typeof CATEGORIES[number];
type WardrobeSection = 'accepted' | 'pending' | 'all';

export const Wardrobe: React.FC = () => {
  const {
    currentUser,
    isBootstrapping,
    wardrobe,
    wardrobeLoading,
    wardrobeLoaded,
    wardrobeError,
    wardrobeAuthError,
    refreshData,
    refreshWardrobe,
    deleteMultipleClothingItems,
    showToast,
  } = useApp();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  // Trigger recovery fetch if user is authenticated and wardrobe hasn't loaded yet
  useEffect(() => {
    if (currentUser?.id && !isBootstrapping && !wardrobeLoaded && !wardrobeLoading) {
      refreshWardrobe();
    }
  }, [currentUser?.id, isBootstrapping, wardrobeLoaded, wardrobeLoading, refreshWardrobe]);

  // Section Tab: default to URL param or 'accepted' (or 'pending' if items exist and param set)
  const initialSection = (searchParams.get('tab') as WardrobeSection) || 'accepted';
  const [wardrobeSection, setWardrobeSection] = useState<WardrobeSection>(initialSection);

  const [activeCategory, setActiveCategory] = useState<CategoryFilter>('All');
  const [selectedWardrobeGroup, setSelectedWardrobeGroup] = useState<string>('all');
  const [laundryFilter, setLaundryFilter] = useState<'all' | 'clean' | 'in_laundry' | 'unavailable'>('all');
  const [colorFilter, setColorFilter] = useState<string>('all');
  const [seasonFilter, setSeasonFilter] = useState<string>('all');
  const [usageFilter, setUsageFilter] = useState<string>('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [favoritesOnly, setFavoritesOnly] = useState(false);
  const [addModalOpen, setAddModalOpen] = useState(false);
  const [batchModalOpen, setBatchModalOpen] = useState(false);
  const [sortBy, setSortBy] = useState<'recent' | 'wears' | 'last_worn' | 'name'>('recent');
  const [visibleCount, setVisibleCount] = useState(40);

  // Review Modal State
  const [reviewModalOpen, setReviewModalOpen] = useState(false);
  const [reviewModalIndex, setReviewModalIndex] = useState(0);
  const [isBulkAccepting, setIsBulkAccepting] = useState(false);

  // Multi-select delete state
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

  const handleBulkDelete = async () => {
    if (selectedIds.size === 0 || isBulkDeleting) return;
    setIsBulkDeleting(true);
    try {
      await deleteMultipleClothingItems(Array.from(selectedIds));
      exitSelectionMode();
    } finally {
      setIsBulkDeleting(false);
    }
  };

  // Sync tab state with URL search param
  useEffect(() => {
    const tabParam = searchParams.get('tab') as WardrobeSection;
    if (tabParam && ['accepted', 'pending', 'all'].includes(tabParam) && tabParam !== wardrobeSection) {
      setWardrobeSection(tabParam);
    }
  }, [searchParams]);

  const handleTabChange = (sec: WardrobeSection) => {
    setWardrobeSection(sec);
    setSearchParams({ tab: sec });
  };

  // Segregate items by lifecycle: Pending Review vs Accepted Clothing
  const pendingItems = useMemo(() => {
    return wardrobe.filter((item) => {
      const isFailed = item.processingStatus === 'failed' || item.processingStage === 'failed';
      const isProcessing =
        item.processingStatus === 'queued' ||
        item.processingStatus === 'processing' ||
        item.processingStage === 'queued' ||
        item.processingStage === 'analyzing_clothing';
      const isReadyForReview =
        item.reviewRequired ||
        item.processingStatus === 'ready_for_review' ||
        item.processingStatus === 'manual_review_required' ||
        item.processingStatus === 'predictions_ready';
      const isNotFinalized = item.isFinalized === false;

      return isFailed || isProcessing || isReadyForReview || isNotFinalized;
    });
  }, [wardrobe]);

  const acceptedItems = useMemo(() => {
    return wardrobe.filter((item) => {
      const isLuxuryItem = item.isVaultItem ?? item.is_vault_item ?? item.isLuxury ?? false;
      if (isLuxuryItem) return false;
      const isPending =
        item.reviewRequired ||
        item.isFinalized === false ||
        ['predictions_ready', 'ready_for_review', 'manual_review_required', 'queued', 'processing', 'failed'].includes(
          item.processingStatus || ''
        );
      return !isPending;
    });
  }, [wardrobe]);

  const failedCount = pendingItems.filter(
    (item) => item.processingStatus === 'failed' || item.processingStage === 'failed',
  ).length;

  const readyToReviewItems = useMemo(() => {
    return pendingItems.filter((item) => {
      const isReady =
        item.processingStatus === 'ready_for_review' ||
        item.processingStatus === 'predictions_ready' ||
        item.processingStatus === 'manual_review_required' ||
        Boolean(item.reviewRequired);
      const isFailed = item.processingStatus === 'failed' || item.processingStage === 'failed';
      const isStillProcessing =
        item.processingStatus === 'queued' ||
        item.processingStatus === 'processing' ||
        item.processingStage === 'queued' ||
        item.processingStage === 'analyzing_clothing' ||
        item.processingStage === 'claimed_by_worker';
      return isReady && !isFailed && !isStillProcessing;
    });
  }, [pendingItems]);

  // Active polling: auto-refresh while any garment is actively queued or processing
  const hasActiveProcessingItems = useMemo(() => {
    return wardrobe.some(
      (item) =>
        item.processingStatus === 'queued' ||
        item.processingStatus === 'processing' ||
        item.processingStage === 'queued' ||
        item.processingStage === 'analyzing_clothing'
    );
  }, [wardrobe]);

  useEffect(() => {
    if (!hasActiveProcessingItems) return;
    const interval = setInterval(() => {
      refreshWardrobe();
    }, 5000);
    return () => clearInterval(interval);
  }, [hasActiveProcessingItems, refreshWardrobe]);

  const totalItems = wardrobe.length;

  // Laundry Status Counts
  const cleanCount = acceptedItems.filter(
    (i) => !(i.laundryStatus || i.laundry_status) || (i.laundryStatus || i.laundry_status) === 'clean'
  ).length;
  const inLaundryCount = acceptedItems.filter(
    (i) => (i.laundryStatus || i.laundry_status) === 'in_laundry'
  ).length;
  const unavailableCount = acceptedItems.filter(
    (i) => (i.laundryStatus || i.laundry_status) === 'unavailable'
  ).length;

  // Filter items based on current section, category, search, and sort
  const displayItems = useMemo(() => {
    const baseList =
      wardrobeSection === 'pending'
        ? pendingItems
        : wardrobeSection === 'accepted'
          ? acceptedItems
          : wardrobe;

    return baseList
      .filter((item) => {
        if (favoritesOnly && !item.isFavorite) {
          return false;
        }

        // Laundry status matching (applies to accepted and all tabs)
        if (wardrobeSection !== 'pending' && laundryFilter !== 'all') {
          const st = item.laundryStatus || item.laundry_status || 'clean';
          if (laundryFilter === 'clean' && st !== 'clean') return false;
          if (laundryFilter === 'in_laundry' && st !== 'in_laundry') return false;
          if (laundryFilter === 'unavailable' && st !== 'unavailable') return false;
        }

        // My Wardrobe defaults to Daily Rotation (excludes Luxury Clothing in Occasion Vault)
        if (wardrobeSection !== 'pending' && selectedWardrobeGroup !== 'luxury_special') {
          const isVault = item.isVaultItem ?? item.is_vault_item ?? item.isLuxury ?? false;
          if (isVault) return false;
        }

        // Wardrobe Collection Group filter
        if (wardrobeSection !== 'pending' && selectedWardrobeGroup !== 'all') {
          const groups = item.wardrobeGroups || item.wardrobe_groups || [];
          const wearTier = item.wearTier || item.wear_tier;
          const isLux = item.isLuxury || item.is_luxury;
          const cat = (item.category || '').toLowerCase();
          if (selectedWardrobeGroup === 'luxury_special') {
            if (!(item.isVaultItem ?? item.is_vault_item ?? isLux)) {
              return false;
            }
          } else if (selectedWardrobeGroup === 'traditional_festive') {
            const isEthnic = ['saree', 'blouse', 'kurta', 'kurti', 'salwar', 'churidar', 'lehenga', 'sherwani', 'dupatta'].includes(cat);
            if (!groups.includes('traditional_festive') && !isEthnic) {
              return false;
            }
          } else if (selectedWardrobeGroup === 'party_evening') {
            if (!groups.includes('party_evening') && wearTier !== 'elevated' && !item.style?.toLowerCase().includes('party')) {
              return false;
            }
          } else if (selectedWardrobeGroup === 'daily_work') {
            if (!groups.includes('daily_work') && wearTier === 'luxury_special' && isLux) {
              return false;
            }
          }
        }

        const cat = (item.category || '').toLowerCase();

        if (wardrobeSection !== 'pending' && colorFilter !== 'all') {
          if ((item.color || '').toLowerCase() !== colorFilter.toLowerCase()) {
            return false;
          }
        }

        if (wardrobeSection !== 'pending' && seasonFilter !== 'all') {
          const itemSeasons = Array.isArray(item.seasons) && item.seasons.length > 0
            ? item.seasons.map((s) => s.toLowerCase())
            : (item.season ? [item.season.toLowerCase()] : []);
          if (!itemSeasons.some((s) => s.includes(seasonFilter.toLowerCase()))) {
            return false;
          }
        }

        if (wardrobeSection !== 'pending' && usageFilter !== 'all') {
          const itemUsages = Array.isArray(item.usages) && item.usages.length > 0
            ? item.usages.map((u) => u.toLowerCase())
            : (item.style ? [item.style.toLowerCase()] : []);
          if (!itemUsages.some((u) => u === usageFilter.toLowerCase())) {
            return false;
          }
        }

        // Category filter matching (applies to accepted and all tabs)
        if (wardrobeSection !== 'pending' && activeCategory !== 'All') {
          if (
            activeCategory === 'Tops & Shirts' &&
            !['tops', 'shirt', 't_shirt', 't-shirt'].includes(cat)
          ) {
            return false;
          }
          if (
            activeCategory === 'Bottoms & Jeans' &&
            !['bottoms', 'jeans', 'pants', 'salwar', 'churidar'].includes(cat)
          ) {
            return false;
          }
          if (
            activeCategory === 'Indian Ethnic' &&
            !['saree', 'blouse', 'kurta', 'kurti', 'salwar', 'churidar', 'lehenga', 'sherwani', 'dupatta'].includes(
              cat
            )
          ) {
            return false;
          }
          if (
            activeCategory === 'Dresses & Skirts' &&
            !['dresses', 'western_dress', 'skirt', 'dress'].includes(cat)
          ) {
            return false;
          }
          if (
            activeCategory === 'Outerwear & Blazers' &&
            !['outerwear', 'jacket', 'blazer', 'coat'].includes(cat)
          ) {
            return false;
          }
          if (
            activeCategory === 'Footwear' &&
            !['shoes', 'sneakers', 'sandals', 'heels', 'flats', 'formal_shoes', 'boots'].includes(cat)
          ) {
            return false;
          }
          if (
            activeCategory === 'Accessories' &&
            !['accessories', 'bags', 'handbag', 'backpack', 'belt', 'watch', 'scarf', 'other_accessory'].includes(
              cat
            )
          ) {
            return false;
          }
        }

        // Search Query matching
        if (searchQuery.trim()) {
          const q = searchQuery.toLowerCase();
          const matchesName = (item.name || '').toLowerCase().includes(q);
          const matchesCategory = cat.includes(q);
          const matchesBrand = (item.brand || '').toLowerCase().includes(q);
          const matchesColor = (item.color || '').toLowerCase().includes(q);
          const matchesSecColor = (item.secondaryColor || '').toLowerCase().includes(q);
          const matchesPattern = (item.pattern || '').toLowerCase().includes(q);
          const matchesMaterial = (item.material || '').toLowerCase().includes(q);
          const matchesStyle = (item.style || '').toLowerCase().includes(q);

          if (
            !matchesName &&
            !matchesCategory &&
            !matchesBrand &&
            !matchesColor &&
            !matchesSecColor &&
            !matchesPattern &&
            !matchesMaterial &&
            !matchesStyle
          ) {
            return false;
          }
        }

        return true;
      })
      .sort((a, b) => {
        if (sortBy === 'wears') return (b.timesWorn || 0) - (a.timesWorn || 0);
        if (sortBy === 'last_worn') {
          const da = new Date(a.lastWornOn || a.last_worn_on || a.lastWorn || 0).getTime();
          const db = new Date(b.lastWornOn || b.last_worn_on || b.lastWorn || 0).getTime();
          return db - da;
        }
        if (sortBy === 'name') return a.name.localeCompare(b.name);
        return new Date(b.createdAt || 0).getTime() - new Date(a.createdAt || 0).getTime();
      });
  }, [
    wardrobeSection,
    pendingItems,
    acceptedItems,
    wardrobe,
    activeCategory,
    searchQuery,
    sortBy,
    favoritesOnly,
    laundryFilter,
    selectedWardrobeGroup,
    colorFilter,
    seasonFilter,
    usageFilter,
  ]);

  // Handle opening review modal for an item
  const handleOpenReview = (item: ClothingItem) => {
    const idx = readyToReviewItems.findIndex((p) => p.id === item.id);
    if (idx < 0) return;
    setReviewModalIndex(idx);
    setReviewModalOpen(true);
  };

  // Handle reviewing all pending items sequentially
  const handleReviewAllPending = () => {
    if (readyToReviewItems.length === 0) return;
    setReviewModalIndex(0);
    setReviewModalOpen(true);
  };

  // Bulk accept all items whose AI predictions are completed
  const handleBulkAcceptAll = async () => {
    if (readyToReviewItems.length === 0) return;
    const count = readyToReviewItems.length;
    if (
      !confirm(
        `Accept all ${count} AI-analyzed garments with their predicted attributes and add them to your closet?`
      )
    ) {
      return;
    }

    setIsBulkAccepting(true);
    try {
      const itemIds = readyToReviewItems.map((i) => i.id);
      const res = await api.clothing.bulkFinalize(itemIds);
      showToast(res.message || `Successfully accepted ${res.finalizedCount} garments!`, 'success');
      await refreshWardrobe();
    } catch (err: any) {
      showToast(err.message || 'Bulk acceptance failed.', 'info');
    } finally {
      setIsBulkAccepting(false);
    }
  };

  return (
    <AppShell>
      <PullToRefresh onRefresh={refreshWardrobe}>
        {/* Page Header */}
        <EditorialPageHeader
          title="My"
          italicTitle="Wardrobe"
          description={`${acceptedItems.length} active pieces${
            pendingItems.length > 0 ? ` · ${pendingItems.length} pending review` : ''
          }`}
          actions={
            <div className="flex items-center gap-2 flex-wrap">
              {displayItems.length > 0 && (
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
              )}
              <Button
                variant="outline"
                size="sm"
                onClick={() => navigate('/insights?tab=gaps')}
                className="rounded-[2px] border-[#DDD8CC] dark:border-[#343B36] text-[#232923] dark:text-[#F5F1E8] text-xs"
                icon={<Layers className="w-3.5 h-3.5 text-[#23483E] dark:text-[#79A896]" />}
              >
                Gap Analysis
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setBatchModalOpen(true)}
                className="rounded-[2px] border-[#DDD8CC] dark:border-[#343B36] text-[#232923] dark:text-[#F5F1E8] text-xs"
                icon={<Layers className="w-3.5 h-3.5" />}
              >
                Batch Upload
              </Button>
              <Button
                variant="primary"
                size="sm"
                onClick={() => setAddModalOpen(true)}
                className="rounded-[3px] bg-[#23483E] hover:bg-[#1A362E] text-[#F5F1E8] text-xs font-medium"
                icon={<Plus className="w-3.5 h-3.5" />}
              >
                Add Piece
              </Button>
            </div>
          }
        />

        {/* Inline Batch Uploader (no popup modal) */}
        {batchModalOpen && (
          <Suspense fallback={null}>
            <BatchUploadModal
              isOpen={batchModalOpen}
              onClose={() => setBatchModalOpen(false)}
              onCompleted={() => {
                refreshWardrobe();
                handleTabChange('pending');
              }}
            />
          </Suspense>
        )}

        {/* Inline Background Batch Upload Activity */}
        <InlineBatchActivity onOpenPendingReview={() => handleTabChange('pending')} />

        {/* Section Navigation Tabs + Subtle Occasion Vault Link */}
        <div className="flex flex-wrap items-center justify-between gap-3 mb-6 border-b border-[#DDD8CC] dark:border-[#343B36]">
          <div className="flex items-center gap-6 overflow-x-auto hide-scrollbar">
            <button
              onClick={() => handleTabChange('accepted')}
              className={`py-3 text-xs font-medium transition-colors flex items-center gap-2 whitespace-nowrap cursor-pointer border-b-2 -mb-px ${
                wardrobeSection === 'accepted'
                  ? 'border-[#232923] dark:border-[#F5F1E8] text-[#232923] dark:text-[#F5F1E8]'
                  : 'border-transparent text-[#656A63] dark:text-[#A3ABA5] hover:text-[#232923] dark:hover:text-[#F5F1E8]'
              }`}
            >
              <CheckCircle2 className="w-3.5 h-3.5" />
              <span>Accepted Closet</span>
              <span className="text-[11px] px-1.5 py-0.5 rounded-[2px] bg-[#EFEAE0] dark:bg-[#262C28] text-[#232923] dark:text-[#F5F1E8]">
                {acceptedItems.length}
              </span>
            </button>

            <button
              onClick={() => handleTabChange('pending')}
              className={`py-3 text-xs font-medium transition-colors flex items-center gap-2 whitespace-nowrap cursor-pointer border-b-2 -mb-px ${
                wardrobeSection === 'pending'
                  ? 'border-[#23483E] dark:border-[#79A896] text-[#232923] dark:text-[#F5F1E8]'
                  : 'border-transparent text-[#656A63] dark:text-[#A3ABA5] hover:text-[#232923] dark:hover:text-[#F5F1E8]'
              }`}
            >
              <Clock className="w-3.5 h-3.5 text-[#23483E] dark:text-[#79A896]" />
              <span>Pending Review</span>
              {pendingItems.length > 0 && (
                <span
                  className={`text-[11px] px-1.5 py-0.5 rounded-[2px] font-medium ${
                    wardrobeSection === 'pending'
                      ? 'bg-[#23483E] text-white'
                      : 'bg-[#23483E]/12 text-[#23483E] dark:text-[#79A896]'
                  }`}
                >
                  {pendingItems.length}
                </span>
              )}
            </button>

            <button
              onClick={() => handleTabChange('all')}
              className={`py-3 text-xs font-medium transition-colors flex items-center gap-2 whitespace-nowrap cursor-pointer border-b-2 -mb-px ${
                wardrobeSection === 'all'
                  ? 'border-[#232923] dark:border-[#F5F1E8] text-[#232923] dark:text-[#F5F1E8]'
                  : 'border-transparent text-[#656A63] dark:text-[#A3ABA5] hover:text-[#232923] dark:hover:text-[#F5F1E8]'
              }`}
            >
              <span>All Clothing</span>
              <span className="text-[11px] px-1.5 py-0.5 rounded-[2px] bg-[#EFEAE0] dark:bg-[#262C28] text-[#232923] dark:text-[#F5F1E8]">
                {totalItems}
              </span>
            </button>
          </div>

          {wardrobeSection !== 'pending' && (
            <button
              onClick={() => navigate('/vault')}
              className="mb-2 sm:mb-0 inline-flex items-center gap-2 px-3 py-1.5 rounded-[3px] bg-[#E3B29D]/50 dark:bg-[#C96C4B]/20 text-[#232923] dark:text-[#F5F1E8] hover:bg-[#E3B29D]/75 text-xs font-medium transition-colors cursor-pointer"
              title="Safeguard gala attire, wedding outfits, and reserved pieces"
            >
              <Crown className="w-3.5 h-3.5 text-[#C96C4B]" />
              <span>Occasion Vault</span>
            </button>
          )}
        </div>

        {/* Pending Review Action Banner (Only in Pending Review Tab) */}
        {wardrobeSection === 'pending' && pendingItems.length > 0 && (
          <div className="mb-8 p-5 rounded-[3px] bg-[#EFEAE0] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2">
                <Clock className="w-4 h-4 text-[#23483E] dark:text-[#79A896]" />
                <h3 className="font-serif text-xl text-[#232923] dark:text-[#F5F1E8]">
                  <span>{readyToReviewItems.length} item{readyToReviewItems.length === 1 ? '' : 's'} ready for review</span>
                </h3>
              </div>
              <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] mt-1 font-sans">
                {failedCount > 0 && <span>{failedCount} failed. Check the upload error before retrying. </span>}
                {pendingItems.length - failedCount - readyToReviewItems.length > 0 && (
                  <span>{pendingItems.length - failedCount - readyToReviewItems.length} awaiting analysis. </span>
                )}
                {readyToReviewItems.length > 0 && 'Confirm garment tags to include these pieces in outfits.'}
              </p>
            </div>

            <div className="flex items-center gap-2 flex-wrap">
              {readyToReviewItems.length > 0 && (
                <>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={handleBulkAcceptAll}
                    isLoading={isBulkAccepting}
                    loadingText="Accepting All..."
                    className="rounded-[2px] border-[#DDD8CC] dark:border-[#343B36] text-xs"
                    icon={<Check className="w-3.5 h-3.5 text-[#23483E] dark:text-[#79A896]" />}
                  >
                    Accept All ({readyToReviewItems.length})
                  </Button>
                  <Button
                    variant="primary"
                    size="sm"
                    onClick={handleReviewAllPending}
                    className="rounded-[2px] bg-[#23483E] hover:bg-[#1A362E] text-white text-xs font-medium"
                    icon={<CheckCircle2 className="w-3.5 h-3.5" />}
                  >
                    Review Next
                  </Button>
                </>
              )}
            </div>
          </div>
        )}

        {/* Compact Search, Category & Attribute Toolbar */}
        <div className="space-y-3 mb-8">
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="relative flex-1 min-w-[220px]">
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search by name, fabric, pattern, color, brand, or style..."
                className="w-full bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] rounded-[2px] pl-10 pr-4 py-2.5 min-h-[42px] text-sm text-[#232923] dark:text-[#F5F1E8] placeholder:text-[#656A63]/70 focus:outline-none focus:border-[#23483E] dark:focus:border-[#79A896] transition-colors"
              />
              <Search className="w-4 h-4 text-[#656A63] dark:text-[#A3ABA5] absolute left-3.5 top-3.5" />
            </div>

            <div className="flex items-center gap-1 bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] rounded-[2px] px-2 min-h-[42px] text-xs">
              <ArrowUpDown className="w-3.5 h-3.5 text-[#656A63] dark:text-[#A3ABA5]" />
              <select
                aria-label="Sort wardrobe"
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as any)}
                className="bg-transparent border-none text-[#232923] dark:text-[#F5F1E8] text-xs py-2 pr-2 pl-1 focus:outline-none cursor-pointer font-medium"
              >
                <option value="recent">Recently Added</option>
                <option value="last_worn">Last Worn</option>
                <option value="wears">Most Worn</option>
                <option value="name">Alphabetical</option>
              </select>
            </div>

            <button
              onClick={() => setFavoritesOnly(!favoritesOnly)}
              title="Filter Favorite Garments"
              className={`flex items-center gap-1.5 px-3.5 py-2 min-h-[42px] rounded-[2px] text-xs font-medium border transition-colors cursor-pointer ${
                favoritesOnly
                  ? 'bg-[#23483E]/10 dark:bg-[#79A896]/15 border-[#23483E]/40 dark:border-[#79A896]/40 text-[#23483E] dark:text-[#79A896]'
                  : 'bg-white dark:bg-[#1F2421] border-[#DDD8CC] dark:border-[#343B36] text-[#232923] dark:text-[#F5F1E8] hover:bg-[#EFEAE0] dark:hover:bg-[#262C28]'
              }`}
            >
              <Heart className={`w-3.5 h-3.5 ${favoritesOnly ? 'fill-[#23483E] text-[#23483E] dark:fill-[#79A896] dark:text-[#79A896]' : 'text-[#656A63]'}`} />
              <span>Favorites</span>
            </button>
          </div>

          {wardrobeSection !== 'pending' && (
            <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pt-1">
              {/* Curated Category Browsing */}
              <div className="flex items-center gap-1.5 overflow-x-auto pb-1 hide-scrollbar">
                {CATEGORIES.map((cat) => (
                  <button
                    key={cat}
                    onClick={() => setActiveCategory(cat)}
                    className={`text-xs px-3 py-1.5 min-h-[34px] rounded-[2px] whitespace-nowrap transition-colors font-medium cursor-pointer ${
                      activeCategory === cat
                        ? 'bg-[#232923] dark:bg-[#F5F1E8] text-[#F5F1E8] dark:text-[#171A18]'
                        : 'text-[#656A63] dark:text-[#A3ABA5] hover:text-[#232923] dark:hover:text-[#F5F1E8] hover:bg-[#EFEAE0] dark:hover:bg-[#262C28]'
                    }`}
                  >
                    {cat}
                  </button>
                ))}
              </div>

              {/* Compact Attribute Filters */}
              <div className="flex items-center gap-2 overflow-x-auto pb-1 hide-scrollbar shrink-0">
                <select
                  aria-label="Filter by status"
                  value={laundryFilter}
                  onChange={(e) => setLaundryFilter(e.target.value as any)}
                  className="bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] rounded-[2px] text-xs px-2.5 py-1.5 min-h-[34px] text-[#232923] dark:text-[#F5F1E8] cursor-pointer"
                >
                  <option value="all">All Status</option>
                  <option value="clean">Clean ({cleanCount})</option>
                  <option value="in_laundry">In Laundry ({inLaundryCount})</option>
                  <option value="unavailable">Unavailable ({unavailableCount})</option>
                </select>

                <select
                  aria-label="Filter by collection"
                  value={selectedWardrobeGroup}
                  onChange={(e) => setSelectedWardrobeGroup(e.target.value)}
                  className="bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] rounded-[2px] text-xs px-2.5 py-1.5 min-h-[34px] text-[#232923] dark:text-[#F5F1E8] cursor-pointer"
                >
                  <option value="all">All Collections</option>
                  <option value="daily_work">Daily & Work</option>
                  <option value="party_evening">Party & Evening</option>
                  <option value="luxury_special">Luxury & Special</option>
                  <option value="traditional_festive">Traditional & Festive</option>
                </select>

                <select
                  aria-label="Filter by color"
                  value={colorFilter}
                  onChange={(e) => setColorFilter(e.target.value)}
                  className="bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] rounded-[2px] text-xs px-2.5 py-1.5 min-h-[34px] text-[#232923] dark:text-[#F5F1E8] cursor-pointer"
                >
                  <option value="all">All Colors</option>
                  {Array.from(new Set(acceptedItems.map((i) => i.color).filter((c) => Boolean(c) && String(c) !== 'Unknown'))).sort().map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </select>

                <select
                  aria-label="Filter by season"
                  value={seasonFilter}
                  onChange={(e) => setSeasonFilter(e.target.value)}
                  className="bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] rounded-[2px] text-xs px-2.5 py-1.5 min-h-[34px] text-[#232923] dark:text-[#F5F1E8] cursor-pointer"
                >
                  <option value="all">All Seasons</option>
                  {['All Seasons', 'Summer', 'Winter', 'Spring', 'Autumn'].map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>

                <select
                  aria-label="Filter by usage"
                  value={usageFilter}
                  onChange={(e) => setUsageFilter(e.target.value)}
                  className="bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] rounded-[2px] text-xs px-2.5 py-1.5 min-h-[34px] text-[#232923] dark:text-[#F5F1E8] cursor-pointer"
                >
                  <option value="all">All Usages</option>
                  {['Casual', 'Smart Casual', 'Formal', 'Party', 'Sports', 'Ethnic'].map((u) => (
                    <option key={u} value={u}>{u}</option>
                  ))}
                </select>
              </div>
            </div>
          )}
        </div>

        {/* Error / Unauthorized Notice (when cached items still exist) */}
        {wardrobeError && wardrobe.length > 0 && (
          <div className="mb-6 p-4 rounded-[3px] bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-900 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5 text-rose-800 dark:text-rose-200 text-xs font-sans">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{wardrobeError}</span>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => (wardrobeAuthError ? navigate('/login') : refreshWardrobe())}
              className="rounded-[2px] text-xs shrink-0"
            >
              {wardrobeAuthError ? 'Sign In' : 'Retry'}
            </Button>
          </div>
        )}

        {/* Loading / Unauthorized / Error / Empty States and Garment Grids */}
        {isBootstrapping || (wardrobeLoading && wardrobe.length === 0) ? (
          <GarmentSkeletonGrid count={8} />
        ) : wardrobeAuthError && wardrobe.length === 0 ? (
          <div className="text-center py-20 bg-white dark:bg-[#1F2421] rounded-[3px] border border-[#DDD8CC] dark:border-[#343B36] p-8">
            <AlertCircle className="w-10 h-10 text-[#23483E] dark:text-[#79A896] mx-auto mb-3" />
            <h3 className="font-serif text-2xl font-normal text-[#232923] dark:text-[#F5F1E8]">
              Session Verification Required
            </h3>
            <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] mt-2 max-w-sm mx-auto font-sans leading-relaxed">
              {wardrobeError || 'Your session expired. Please sign in again to access your wardrobe.'}
            </p>
            <div className="flex items-center justify-center gap-2 mt-6">
              <Button
                variant="primary"
                size="sm"
                onClick={() => navigate('/login')}
                className="rounded-[2px] bg-[#23483E] hover:bg-[#1A362E] text-white text-xs font-medium"
              >
                Sign In
              </Button>
            </div>
          </div>
        ) : wardrobeError && wardrobe.length === 0 ? (
          <div className="text-center py-20 bg-white dark:bg-[#1F2421] rounded-[3px] border border-rose-200 dark:border-rose-900 p-8">
            <AlertCircle className="w-10 h-10 text-rose-600 dark:text-rose-400 mx-auto mb-3" />
            <h3 className="font-serif text-2xl font-normal text-[#232923] dark:text-[#F5F1E8]">
              Could Not Load Wardrobe
            </h3>
            <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] mt-2 max-w-sm mx-auto font-sans leading-relaxed">
              {wardrobeError}
            </p>
            <div className="flex items-center justify-center gap-2 mt-6">
              <Button
                variant="primary"
                size="sm"
                onClick={() => refreshWardrobe()}
                className="rounded-[2px] bg-[#23483E] hover:bg-[#1A362E] text-white text-xs font-medium"
                icon={<RefreshCw className="w-4 h-4" />}
              >
                Retry Loading
              </Button>
            </div>
          </div>
        ) : wardrobeSection === 'pending' ? (
          displayItems.length === 0 ? (
            <div className="text-center py-20 bg-white dark:bg-[#1F2421] rounded-[3px] border border-[#DDD8CC] dark:border-[#343B36] p-8">
              <div className="w-12 h-12 rounded-[2px] bg-[#23483E]/10 dark:bg-[#79A896]/15 text-[#23483E] dark:text-[#79A896] flex items-center justify-center mx-auto mb-3">
                <CheckCircle2 className="w-6 h-6" />
              </div>
              <h3 className="font-serif text-2xl font-normal text-[#232923] dark:text-[#F5F1E8]">
                All Uploaded Garments Reviewed
              </h3>
              <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] mt-2 max-w-sm mx-auto font-sans leading-relaxed">
                There are no pending garments requiring review. All AI-analyzed pieces have been accepted into your capsule closet.
              </p>
              <div className="flex items-center justify-center gap-2 mt-6">
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => handleTabChange('accepted')}
                  className="rounded-[2px] bg-[#232923] hover:bg-[#353734] dark:bg-[#F5F1E8] dark:text-[#171A18] text-white text-xs font-medium"
                >
                  View Active Closet
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setBatchModalOpen(true)}
                  className="rounded-[2px] border-[#DDD8CC] dark:border-[#343B36] text-xs"
                  icon={<Layers className="w-4 h-4" />}
                >
                  Batch Upload More
                </Button>
              </div>
            </div>
          ) : (
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4 sm:gap-6">
              {displayItems.map((item) => (
                <PendingReviewCard
                  key={item.id}
                  item={item}
                  onReview={handleOpenReview}
                  onAccepted={() => refreshWardrobe()}
                  selectionMode={selectionMode}
                  isSelected={selectedIds.has(item.id)}
                  onToggleSelect={toggleSelect}
                />
              ))}
            </div>
          )
        ) : displayItems.length === 0 ? (
          <div className="text-center py-20 bg-white dark:bg-[#1F2421] rounded-[3px] border border-[#DDD8CC] dark:border-[#343B36] p-8">
            <Shirt className="w-10 h-10 text-[#23483E] dark:text-[#79A896] mx-auto mb-3 opacity-60" />
            <h3 className="font-serif text-2xl font-normal text-[#232923] dark:text-[#F5F1E8]">
              {searchQuery
                ? `No garments matching "${searchQuery}"`
                : wardrobeSection === 'accepted' && pendingItems.length > 0
                  ? `${pendingItems.length} Garment${pendingItems.length === 1 ? '' : 's'} Pending Review`
                  : 'Your Capsule Closet is Empty'}
            </h3>
            <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] mt-2 max-w-sm mx-auto font-sans leading-relaxed">
              {wardrobeSection === 'accepted' && pendingItems.length > 0
                ? 'Review and accept your uploaded pieces in Pending Review to add them to your active closet.'
                : 'Add your clothing pieces via camera capture, device gallery, or image upload to unlock Daily Fits and outfit intelligence.'}
            </p>
            <div className="flex items-center justify-center gap-2 mt-6">
              {wardrobeSection === 'accepted' && pendingItems.length > 0 && (
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => handleTabChange('pending')}
                  className="rounded-[2px] bg-[#23483E] hover:bg-[#1A362E] text-white text-xs font-medium"
                  icon={<CheckCircle2 className="w-4 h-4" />}
                >
                  Review Pending ({pendingItems.length})
                </Button>
              )}
              <Button
                variant="outline"
                size="sm"
                onClick={() => setBatchModalOpen(true)}
                className="rounded-[2px] border-[#DDD8CC] dark:border-[#343B36] text-xs"
                icon={<Layers className="w-4 h-4" />}
              >
                Batch Upload
              </Button>
              <Button
                variant="primary"
                size="sm"
                onClick={() => setAddModalOpen(true)}
                className="rounded-[2px] bg-[#232923] hover:bg-[#353734] dark:bg-[#F5F1E8] dark:text-[#171A18] text-white text-xs font-medium"
                icon={<Plus className="w-4 h-4" />}
              >
                Add Garment
              </Button>
            </div>
          </div>
        ) : (
          <div className="space-y-6">
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4 sm:gap-5">
              {displayItems.slice(0, visibleCount).map((item) => (
                <ClothingCard
                  key={item.id}
                  item={item}
                  selectionMode={selectionMode}
                  isSelected={selectedIds.has(item.id)}
                  onToggleSelect={toggleSelect}
                />
              ))}
            </div>
            {displayItems.length > visibleCount && (
              <div className="flex justify-center pt-2">
                <Button
                  variant="outline"
                  size="md"
                  onClick={() => setVisibleCount((prev) => prev + 40)}
                >
                  Show more ({displayItems.length - visibleCount} remaining)
                </Button>
              </div>
            )}
          </div>
        )}
      </PullToRefresh>

      {/* Multi-Select Bulk Delete Bar (inline below toolbar on desktop, compact bottom bar on mobile) */}
      {selectionMode && (
        <div className="fixed bottom-20 lg:bottom-6 left-1/2 -translate-x-1/2 z-40 w-[calc(100%-2rem)] max-w-2xl rounded-[4px] bg-[#232923] dark:bg-[#1F2421] text-[#F5F1E8] border border-[#3B423B] shadow-2xl px-4 py-3 flex flex-wrap items-center justify-between gap-3 animate-in fade-in slide-in-from-bottom-3 duration-200">
          <div className="flex items-center gap-3">
            <span className="text-xs font-sans font-semibold">
              {selectedIds.size} selected
            </span>
            <button
              type="button"
              onClick={() => {
                const visibleIds = displayItems.slice(0, visibleCount).map((i) => i.id);
                setSelectedIds(new Set(visibleIds));
                setConfirmBulkDelete(false);
              }}
              className="text-xs font-sans text-[#EBD386] hover:underline cursor-pointer"
            >
              Select all ({Math.min(displayItems.length, visibleCount)})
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
                  onClick={handleBulkDelete}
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

      {/* Add Single Clothing Modal */}
      {addModalOpen && (
        <Suspense fallback={null}>
          <AddClothingModal
            isOpen={addModalOpen}
            onClose={() => setAddModalOpen(false)}
            onSwitchToBatch={() => {
              setAddModalOpen(false);
              setBatchModalOpen(true);
            }}
          />
        </Suspense>
      )}

      {/* Dedicated Clothing Review & Acceptance Modal */}
      {reviewModalOpen && readyToReviewItems.length > 0 && (
        <Suspense fallback={null}>
          <ClothingReviewModal
            isOpen={reviewModalOpen}
            onClose={() => setReviewModalOpen(false)}
            items={readyToReviewItems}
            initialIndex={reviewModalIndex}
            onItemAccepted={() => refreshWardrobe()}
          />
        </Suspense>
      )}
    </AppShell>
  );
};
