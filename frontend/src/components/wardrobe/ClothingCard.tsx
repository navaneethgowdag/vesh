import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Trash2, Edit3, Sparkles, Shirt, RotateCcw, Check, Ban, RefreshCw } from 'lucide-react';
import { ClothingItem } from '../../types';
import { useApp } from '../../context/AppContext';
import { FALLBACK_POST_IMAGE } from '../../utils/imageUrl';
import { useSignedMediaUrl } from '../../utils/mediaDelivery';
import { useAsyncLock } from '../../hooks/useAsyncLock';
import { AtelierSpinner } from '../ui/LuxuryPageLoader';
import { api } from '../../services/api';
import { getOccasionDisplayName } from '../../constants/occasions';
import { formatGarmentName } from '../../utils/garmentName';

interface ClothingCardProps {
  item: ClothingItem;
  onEdit?: (item: ClothingItem) => void;
}

export const ClothingCard: React.FC<ClothingCardProps> = ({ item, onEdit }) => {
  const navigate = useNavigate();
  const { deleteClothingItem, refreshData, showToast } = useApp();
  const { execute: runDelete, isLocked: isDeleting } = useAsyncLock();
  const [isActionLoading, setIsActionLoading] = useState(false);

  const laundryStatus = item.laundryStatus || item.laundry_status || 'clean';
  const trackLaundry = item.trackLaundry !== false && item.track_laundry !== false;
  const wearCount = item.wearCountSinceWash ?? item.wear_count_since_wash ?? 0;
  const maxWears = item.maxWearsOverride || item.max_wears_override || 2;
  const availableFrom = item.availableFrom || item.available_from;
  let returnDayStr = '';
  if (availableFrom) {
    try {
      returnDayStr = new Date(availableFrom).toLocaleDateString(undefined, { weekday: 'short' });
    } catch {}
  }

  const handleLaundryAction = async (e: React.MouseEvent, action: 'wash_now' | 'send_to_laundry' | 'mark_unavailable' | 'restore') => {
    e.stopPropagation();
    setIsActionLoading(true);
    try {
      await api.laundry.itemAction(item.id, action);
      if (action === 'wash_now') showToast(`Marked "${item.name}" as washed clean.`, 'success');
      else if (action === 'send_to_laundry') showToast(`Sent "${item.name}" to laundry.`, 'info');
      else if (action === 'mark_unavailable') showToast(`Marked "${item.name}" as unavailable.`, 'info');
      else if (action === 'restore') showToast(`Restored "${item.name}" to clean status.`, 'success');
      await refreshData();
    } catch (err: any) {
      showToast(err?.message || 'Failed to update laundry status', 'info');
    } finally {
      setIsActionLoading(false);
    }
  };

  const handleDelete = (e: React.MouseEvent) => {
    e.stopPropagation();
    if (confirm(`Remove "${item.name}" from your wardrobe?`)) {
      runDelete(async () => {
        await deleteClothingItem(item.id);
      });
    }
  };

  const handleEdit = (e: React.MouseEvent) => {
    e.stopPropagation();
    if (onEdit) onEdit(item);
  };

  const handleReanalyze = async (e: React.MouseEvent) => {
    e.stopPropagation();
    if (isActionLoading) return;
    setIsActionLoading(true);
    try {
      await api.clothing.reanalyze(item.id);
      showToast(`AI re-analysis ready for "${item.name}". Please review & approve the updated attributes.`, 'info');
      await refreshData(true);
      navigate(`/wardrobe/${item.id}`);
    } catch (err: any) {
      showToast(err?.message || 'Failed to re-analyze garment.', 'info');
    } finally {
      setIsActionLoading(false);
    }
  };

  const { src: cardImageSrc, handleImageError } = useSignedMediaUrl(
    item.thumbnailUrl || item.preferredImageUrl || item.image,
    FALLBACK_POST_IMAGE,
    item.mediaAssetId,
    item.signedImageUrl
  );

  const label = formatGarmentName(item.name, item.category);

  return (
    <div
      onClick={() => navigate(`/wardrobe/${item.id}`)}
      className="group relative bg-white dark:bg-[#1F2421] rounded-[3px] border border-[#DDD8CC] dark:border-[#343B36] overflow-hidden hover:border-[#23483E] dark:hover:border-[#79A896] hover:shadow-soft transition-all duration-200 cursor-pointer flex flex-col"
    >
      {/* Garment Image */}
      <div className="relative aspect-[3/4] bg-[#EFEAE0] dark:bg-[#171A18] overflow-hidden">
        <img
          src={cardImageSrc}
          alt={label}
          onError={handleImageError}
          className="w-full h-full object-cover transition-transform duration-300 ease-out group-hover:scale-[1.03]"
          loading="lazy"
          decoding="async"
        />

        {/* Processing / Status Badges */}
        {!item.isFinalized && (item.processingStatus === 'queued' || item.processingStatus === 'processing') && (
          <span className="absolute top-2.5 left-2.5 bg-[#232923]/90 backdrop-blur-sm text-[#F5F1E8] text-[10px] tracking-[0.06em] font-medium px-2.5 py-1 rounded-[2px] flex items-center gap-1.5 border border-white/10">
            <AtelierSpinner size="xs" className="text-[#EFEAE0]" />
            Analyzing
          </span>
        )}
        {!item.isFinalized && item.processingStatus === 'ready_for_review' && (
          <span className="absolute top-2.5 left-2.5 bg-[#23483E]/95 backdrop-blur-sm text-white text-[10px] tracking-[0.06em] font-medium px-2.5 py-1 rounded-[2px] flex items-center gap-1">
            Review needed
          </span>
        )}
        {!item.isFinalized && item.processingStatus === 'manual_review_required' && (
          <span className="absolute top-2.5 left-2.5 bg-[#EFEAE0]/95 backdrop-blur-sm text-[#232923] text-[10px] tracking-[0.06em] font-semibold px-2.5 py-1 rounded-[2px] flex items-center gap-1 border border-[#DDD8CC]">
            Manual review
          </span>
        )}
        {!item.isFinalized && item.processingStatus === 'failed' && (
          <span className="absolute top-2.5 left-2.5 bg-[#B44D4D]/95 backdrop-blur-sm text-white text-[10px] tracking-[0.06em] font-medium px-2.5 py-1 rounded-[2px] flex items-center gap-1">
            Failed
          </span>
        )}
        {item.isFavorite && !['queued', 'processing', 'ready_for_review', 'manual_review_required', 'failed'].includes(item.processingStatus || '') && (
          <span className="absolute top-2.5 left-2.5 bg-[#232923]/85 backdrop-blur-sm text-[#F5F1E8] p-1.5 rounded-[2px] text-xs" title="Wardrobe Staple">
            <Sparkles className="w-3.5 h-3.5 text-[#EFEAE0] fill-current" />
          </span>
        )}

        {/* Laundry & Wear Badges */}
        {laundryStatus === 'in_laundry' ? (
          <span className="absolute top-2.5 right-2.5 bg-[#EFEAE0]/95 backdrop-blur-sm text-[#232923] text-[10px] font-sans font-medium px-2 py-0.5 rounded-[2px] border border-[#DDD8CC]">
            In laundry{returnDayStr ? ` · ${returnDayStr}` : ''}
          </span>
        ) : laundryStatus === 'unavailable' ? (
          <span className="absolute top-2.5 right-2.5 bg-[#232923]/85 backdrop-blur-sm text-[#EFEAE0] text-[10px] font-sans font-medium px-2 py-0.5 rounded-[2px]">
            Unavailable
          </span>
        ) : trackLaundry ? (
          <span className={`absolute top-2.5 right-2.5 backdrop-blur-sm text-white text-[10px] font-sans font-medium px-2 py-0.5 rounded-[2px] ${
            wearCount >= maxWears - 1 ? 'bg-[#23483E]/90' : 'bg-[#232923]/75'
          }`}>
            {wearCount}/{maxWears} wears
          </span>
        ) : (
          <span className="absolute top-2.5 right-2.5 bg-[#232923]/75 backdrop-blur-sm text-[#F5F1E8] text-[10px] font-sans font-medium px-2 py-0.5 rounded-[2px]">
            {item.timesWorn || 0} wears
          </span>
        )}

        {/* Luxury Vault Indicator */}
        {(item.isLuxury || item.is_luxury || item.wearTier === 'luxury_special' || item.wear_tier === 'luxury_special') && (
          <span className="absolute bottom-2.5 left-2.5 bg-[#232923]/88 backdrop-blur-sm text-[#F5F1E8] text-[10px] tracking-[0.06em] font-medium px-2 py-0.5 rounded-[2px] flex items-center gap-1 border border-[#23483E]/50">
            <Sparkles className="w-2.5 h-2.5 text-[#79A896] fill-current" />
            Vault piece
          </span>
        )}

        {/* Quick action overlay */}
        <div className="absolute inset-0 bg-gradient-to-t from-[#171A18]/75 via-[#171A18]/25 to-[#171A18]/40 opacity-0 group-hover:opacity-100 focus-within:opacity-100 transition-opacity duration-200 flex flex-col justify-between p-3">
          {/* Quick Laundry Status Actions */}
          <div className="flex gap-1.5 flex-wrap">
            {laundryStatus === 'clean' ? (
              <>
                <button
                  onClick={(e) => handleLaundryAction(e, 'wash_now')}
                  disabled={isActionLoading}
                  className="px-2.5 py-1 text-[10px] font-medium bg-[#F5F1E8] hover:bg-white text-[#232923] rounded-[2px] transition-colors cursor-pointer"
                  title="Mark washed (reset wears to 0)"
                >
                  Mark washed
                </button>
                <button
                  onClick={(e) => handleLaundryAction(e, 'send_to_laundry')}
                  disabled={isActionLoading}
                  className="px-2.5 py-1 text-[10px] font-medium bg-[#EFEAE0] hover:bg-[#DDD8CC] text-[#232923] rounded-[2px] transition-colors cursor-pointer"
                  title="Send to laundry now"
                >
                  Laundry
                </button>
                <button
                  onClick={(e) => handleLaundryAction(e, 'mark_unavailable')}
                  disabled={isActionLoading}
                  className="px-2.5 py-1 text-[10px] font-medium bg-[#232923]/90 hover:bg-[#171A18] text-[#EFEAE0] rounded-[2px] transition-colors cursor-pointer"
                  title="Mark unavailable (dry clean, lent, damaged)"
                >
                  Unavailable
                </button>
              </>
            ) : (
              <button
                onClick={(e) => handleLaundryAction(e, 'restore')}
                disabled={isActionLoading}
                className="px-2.5 py-1 text-[10px] font-medium bg-[#23483E] hover:bg-[#1A362E] text-white rounded-[2px] transition-colors cursor-pointer"
                title="Restore as clean"
              >
                Mark clean
              </button>
            )}
          </div>

          <div className="flex gap-1.5 ml-auto">
            <button
              onClick={handleReanalyze}
              disabled={isActionLoading}
              className="p-2 min-h-[36px] min-w-[36px] flex items-center justify-center bg-[#F5F1E8] dark:bg-[#1F2421] text-[#23483E] dark:text-[#79A896] rounded-[2px] hover:bg-white dark:hover:bg-[#343B36] transition-colors disabled:opacity-50 cursor-pointer"
              title="Re-run AI analysis"
              aria-label={`Re-run AI analysis for ${item.name}`}
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isActionLoading ? 'animate-spin' : ''}`} />
            </button>
            {onEdit && (
              <button
                onClick={handleEdit}
                className="p-2 min-h-[36px] min-w-[36px] flex items-center justify-center bg-[#F5F1E8] dark:bg-[#1F2421] text-[#232923] dark:text-[#F5F1E8] rounded-[2px] hover:bg-white dark:hover:bg-[#343B36] transition-colors cursor-pointer"
                title="Edit item"
                aria-label={`Edit ${item.name}`}
              >
                <Edit3 className="w-3.5 h-3.5" />
              </button>
            )}
            <button
              onClick={handleDelete}
              disabled={isDeleting}
              className="p-2 min-h-[36px] min-w-[36px] flex items-center justify-center bg-[#23483E] hover:bg-[#1A362E] text-white rounded-[2px] transition-colors disabled:opacity-50 cursor-pointer"
              title="Delete item"
              aria-label={`Delete ${item.name}`}
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Info Block */}
      <div className="p-3.5 flex-1 flex flex-col justify-between gap-2">
        <div>
          <h3 className="text-[14px] font-sans font-semibold text-[#232923] dark:text-[#F5F1E8] line-clamp-1 group-hover:text-[#23483E] dark:group-hover:text-[#79A896] transition-colors">
            {label}
          </h3>

          <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] mt-0.5 line-clamp-1">
            {item.suitableOccasions && item.suitableOccasions.length > 0
              ? item.suitableOccasions.slice(0, 2).map(getOccasionDisplayName).join(' · ')
              : item.style && String(item.style) !== 'Unclassified'
                ? getOccasionDisplayName(String(item.style))
                : item.season}
          </p>
        </div>
      </div>
    </div>
  );
};
