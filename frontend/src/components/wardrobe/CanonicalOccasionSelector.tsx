import React, { useState } from 'react';
import { Check, AlertCircle, Sparkles, ChevronDown, ChevronUp } from 'lucide-react';
import {
  CANONICAL_OCCASION_GROUPS,
  getOccasionDisplayName,
  toCanonicalOccasionId,
} from '../../constants/occasions';

interface CanonicalOccasionSelectorProps {
  selectedOccasions: string[];
  possiblySuitableOccasions?: string[];
  suitabilityStatus?: string;
  reviewReasons?: string[];
  onChange: (nextOccasions: string[]) => void;
  readOnly?: boolean;
}

export const CanonicalOccasionSelector: React.FC<CanonicalOccasionSelectorProps> = ({
  selectedOccasions,
  possiblySuitableOccasions = [],
  suitabilityStatus = 'unknown',
  reviewReasons = [],
  onChange,
  readOnly = false,
}) => {
  const [showAllGroups, setShowAllGroups] = useState(false);

  const normalizedSelected = Array.from(
    new Set(selectedOccasions.map(toCanonicalOccasionId).filter(Boolean))
  );

  const normalizedPossibly = Array.from(
    new Set(possiblySuitableOccasions.map(toCanonicalOccasionId).filter(Boolean))
  ).filter((id) => !normalizedSelected.includes(id));

  const toggleOccasion = (rawId: string) => {
    if (readOnly) return;
    const canon = toCanonicalOccasionId(rawId);
    if (!canon) return;
    if (normalizedSelected.includes(canon)) {
      onChange(normalizedSelected.filter((id) => id !== canon));
    } else {
      onChange([...normalizedSelected, canon]);
    }
  };

  const statusBadge =
    suitabilityStatus === 'suitable'
      ? {
          label: 'Canonical Match Verified',
          cls: 'bg-[#526052]/12 text-[#3F4D3F] dark:text-[#9CB09C] border-[#526052]/30',
        }
      : suitabilityStatus === 'requires_review'
        ? {
            label: 'Review Suggested',
            cls: 'bg-[#A68B72]/18 text-[#6E533B] dark:text-[#DEC8B4] border-[#A68B72]/40',
          }
        : {
            label: 'Classification Pending',
            cls: 'bg-[#EAE3D8] text-[#59554E] dark:bg-[#2C2723] dark:text-[#C8BFB3] border-[#DDD4C7] dark:border-[#4F453D]',
          };

  return (
    <div className="space-y-3 p-3.5 rounded-[3px] bg-[#FFFFFF] dark:bg-[#211D1A] border border-[#DDD4C7] dark:border-[#38312B]">
      {/* Header + Suitability Status */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <span className="type-label text-[#25231F] dark:text-[#F8F6F1] flex items-center gap-1.5">
            <Sparkles className="w-3.5 h-3.5 text-[#743C49] dark:text-[#D5A6A0]" />
            Suitable Occasions
          </span>
          <p className="type-caption text-[#59554E] dark:text-[#C8BFB3] mt-0.5">
            Multi-occasion compatibility used by TailorBird’s recommendation engine.
          </p>
        </div>
        <span className={`text-[11px] font-sans font-semibold px-2.5 py-0.5 rounded-[2px] border ${statusBadge.cls}`}>
          {statusBadge.label}
        </span>
      </div>

      {/* Review Reasons if any */}
      {reviewReasons.length > 0 && (
        <div className="p-2.5 rounded-[2px] bg-[#EAE3D8]/60 dark:bg-[#2C2723]/70 border border-[#C9B9A6] dark:border-[#4F453D] flex items-start gap-2">
          <AlertCircle className="w-4 h-4 text-[#75624D] dark:text-[#DEC8B4] shrink-0 mt-0.5" />
          <div className="space-y-0.5 type-caption text-[#25231F] dark:text-[#F8F6F1]">
            {reviewReasons.map((reason, idx) => (
              <p key={idx}>{reason}</p>
            ))}
          </div>
        </div>
      )}

      {/* Selected / Active Suitable Occasions */}
      {normalizedSelected.length > 0 ? (
        <div className="flex flex-wrap gap-1.5">
          {normalizedSelected.map((canonId) => (
            <button
              key={canonId}
              type="button"
              disabled={readOnly}
              onClick={() => toggleOccasion(canonId)}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-[2px] text-xs font-sans font-medium border transition-colors ${
                readOnly
                  ? 'bg-[#743C49]/10 border-[#743C49]/30 text-[#743C49] dark:text-[#D5A6A0] cursor-default'
                  : 'bg-[#743C49] border-[#743C49] text-white hover:bg-[#5E303B] cursor-pointer'
              }`}
            >
              <Check className="w-3 h-3" />
              <span>{getOccasionDisplayName(canonId)}</span>
            </button>
          ))}
        </div>
      ) : (
        <p className="type-caption italic text-[#75624D] dark:text-[#C8BFB3]">
          No suitable canonical occasions assigned yet. Select matching occasions below.
        </p>
      )}

      {/* Possibly Suitable Suggestions */}
      {!readOnly && normalizedPossibly.length > 0 && (
        <div className="pt-2 border-t border-[#DDD4C7]/70 dark:border-[#38312B]">
          <span className="block type-label text-[#75624D] dark:text-[#C8BFB3] mb-1.5">
            Borderline Suggestions (Click to Add)
          </span>
          <div className="flex flex-wrap gap-1.5">
            {normalizedPossibly.map((canonId) => (
              <button
                key={canonId}
                type="button"
                onClick={() => toggleOccasion(canonId)}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-[2px] text-xs font-sans font-medium bg-[#EAE3D8]/60 dark:bg-[#2C2723] border border-dashed border-[#A68B72] text-[#25231F] dark:text-[#F8F6F1] hover:border-[#743C49] hover:text-[#743C49] dark:hover:text-[#D5A6A0] transition-colors cursor-pointer"
              >
                <span>+ {getOccasionDisplayName(canonId)}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Expandable Full Canonical Occasion Picker */}
      {!readOnly && (
        <div className="pt-1">
          <button
            type="button"
            onClick={() => setShowAllGroups((prev) => !prev)}
            className="inline-flex items-center gap-1.5 text-xs font-sans font-semibold text-[#743C49] dark:text-[#D5A6A0] hover:underline cursor-pointer"
          >
            <span>{showAllGroups ? 'Hide Full Occasion Taxonomy' : 'Browse All Occasion Categories'}</span>
            {showAllGroups ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
          </button>

          {showAllGroups && (
            <div className="mt-3 space-y-3 pt-3 border-t border-[#DDD4C7] dark:border-[#38312B] max-h-60 overflow-y-auto pr-1">
              {CANONICAL_OCCASION_GROUPS.filter((g) => g.categoryKey !== 'other').map((group) => (
                <div key={group.categoryKey} className="space-y-1.5">
                  <span className="block type-label text-[#59554E] dark:text-[#C8BFB3]">
                    {group.name}
                  </span>
                  <div className="flex flex-wrap gap-1.5">
                    {group.occasions.map((occ) => {
                      const canon = toCanonicalOccasionId(occ.id);
                      const isSelected = normalizedSelected.includes(canon);
                      return (
                        <button
                          key={occ.id}
                          type="button"
                          onClick={() => toggleOccasion(occ.id)}
                          className={`px-2.5 py-1 rounded-[2px] text-xs font-sans font-medium border transition-colors cursor-pointer ${
                            isSelected
                              ? 'bg-[#743C49] border-[#743C49] text-white'
                              : 'bg-[#F8F6F1] dark:bg-[#171412] border-[#DDD4C7] dark:border-[#38312B] text-[#25231F] dark:text-[#F8F6F1] hover:border-[#743C49]'
                          }`}
                        >
                          {occ.name}
                        </button>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
