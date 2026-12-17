import React, { useState, useEffect, useMemo } from 'react';
import { motion } from 'framer-motion';
import {
  BarChart2,
  PieChart,
  Shirt,
  Sparkles,
  TrendingUp,
  Layers,
  Calendar,
  CheckCircle2,
  AlertCircle,
  RefreshCw,
  Award,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { EditorialPageHeader } from '../components/editorial/EditorialPageHeader';
import { useApp } from '../context/AppContext';
import { api } from '../services/api';
import { Button } from '../components/ui/Button';

interface GapAnalysisData {
  total_items: number;
  category_distribution: Record<string, number>;
  formality_distribution: Record<string, number>;
  color_distribution: {
    neutrals?: number;
    accents?: number;
    breakdown?: Record<string, number>;
  };
  occasions_distribution: Record<string, number>;
  wear_stats: {
    recently_worn?: number;
    never_or_rarely_worn?: number;
  };
  gaps: Array<{
    category: string;
    title: string;
    priority: string;
    reason: string;
    evidence: string;
    occasions: string[];
    suggested_garments: string[];
    confidence: number;
  }>;
  last_analyzed_at: string;
  is_balanced: boolean;
}

export const WardrobeInsights: React.FC = () => {
  const { wardrobe, showToast } = useApp();
  const [data, setData] = useState<GapAnalysisData | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);

  const loadInsights = async (force: boolean = false) => {
    if (force) setIsRefreshing(true);
    else setIsLoading(true);

    try {
      const res = await api.wardrobe.getGapAnalysis(force);
      setData(res);
    } catch (err: any) {
      showToast(err?.message || 'Could not load wardrobe insights', 'error');
    } finally {
      setIsLoading(false);
      setIsRefreshing(false);
    }
  };

  useEffect(() => {
    loadInsights();
  }, []);

  // Compute live metrics from wardrobe inventory
  const activeItems = useMemo(() => wardrobe.filter((i) => !i.reviewRequired), [wardrobe]);
  const pendingReviewCount = useMemo(() => wardrobe.filter((i) => i.reviewRequired).length, [wardrobe]);

  // Color breakdown calculations
  const colorCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    activeItems.forEach((i) => {
      const col = (i.color || 'Unspecified').trim();
      counts[col] = (counts[col] || 0) + 1;
    });
    return Object.entries(counts)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 8);
  }, [activeItems]);

  // Formality breakdown
  const formalityScores = useMemo(() => {
    let casual = 0;
    let smartCasual = 0;
    let formal = 0;

    activeItems.forEach((i) => {
      const f = typeof i.formality === 'number' ? i.formality : 0.4;
      if (f < 0.4) casual++;
      else if (f <= 0.7) smartCasual++;
      else formal++;
    });

    const total = activeItems.length || 1;
    return {
      casual: Math.round((casual / total) * 100),
      smartCasual: Math.round((smartCasual / total) * 100),
      formal: Math.round((formal / total) * 100),
      counts: { casual, smartCasual, formal },
    };
  }, [activeItems]);

  // Category distribution
  const categoryCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    activeItems.forEach((i) => {
      const cat = (i.category || 'Other').trim();
      counts[cat] = (counts[cat] || 0) + 1;
    });
    return Object.entries(counts).sort((a, b) => b[1] - a[1]);
  }, [activeItems]);

  // Health Score Calculation
  const healthScore = useMemo(() => {
    if (activeItems.length === 0) return 20;
    let score = 50;
    if (activeItems.length >= 10) score += 15;
    else if (activeItems.length >= 5) score += 8;

    // Has tops and bottoms
    const hasTops = activeItems.some((i) => /shirt|top|tee|sweater|polo/i.test(i.category || ''));
    const hasBottoms = activeItems.some((i) => /jean|pant|trouser|skirt|short/i.test(i.category || ''));
    const hasFootwear = activeItems.some((i) => /shoe|sneaker|heel|boot|sandal/i.test(i.category || ''));

    if (hasTops && hasBottoms) score += 15;
    if (hasFootwear) score += 10;
    if (data?.is_balanced) score += 10;

    return Math.min(score, 100);
  }, [activeItems, data]);

  return (
    <AppShell>
      <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-8 pb-20 space-y-8 select-none">
        {/* Page Header */}
        <EditorialPageHeader
          title="Wardrobe"
          italicTitle="Insights"
          description="Overview of your wardrobe breakdown, colors, and formality mix."
          actions={
            <Button
              variant="outline"
              size="sm"
              onClick={() => loadInsights(true)}
              disabled={isRefreshing}
              className="rounded-[2px] font-sans text-[10px] uppercase tracking-[0.14em] border-[#DEDDD7] dark:border-[#302E29] flex items-center gap-2 cursor-pointer"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isRefreshing ? 'animate-spin' : ''}`} />
              <span>Refresh Analytics</span>
            </Button>
          }
        />

        {/* Editorial Summary Strip */}
        <div className="grid grid-cols-2 md:grid-cols-4 bg-white dark:bg-[#201E1B] border-y border-[#DEDDD7] dark:border-[#302E29] divide-y md:divide-y-0 md:divide-x divide-[#DEDDD7] dark:divide-[#302E29]">
          <div className="p-5 sm:p-6">
            <div className="flex items-center justify-between text-[#73736D] dark:text-[#A3A098] mb-2">
              <span className="text-xs font-medium">Cataloged pieces</span>
              <Shirt className="w-4 h-4 text-[#626B54] dark:text-[#8C967B]" />
            </div>
            <p className="text-3xl sm:text-4xl font-serif text-[#222321] dark:text-[#F2EFE9]">{activeItems.length}</p>
            <p className="text-xs text-[#73736D] dark:text-[#A3A098] mt-1">
              {pendingReviewCount > 0 ? `${pendingReviewCount} pending review` : 'All accepted'}
            </p>
          </div>

          <div className="p-5 sm:p-6">
            <div className="flex items-center justify-between text-[#73736D] dark:text-[#A3A098] mb-2">
              <span className="text-xs font-medium">Wardrobe health</span>
              <Award className="w-4 h-4 text-[#626B54] dark:text-[#8C967B]" />
            </div>
            <p className="text-3xl sm:text-4xl font-serif text-[#222321] dark:text-[#F2EFE9]">
              {healthScore} <span className="text-sm font-sans text-[#73736D] dark:text-[#A3A098]">/ 100</span>
            </p>
            <p className="text-xs text-[#713D46] dark:text-[#B3747D] mt-1 font-medium">
              {healthScore >= 80 ? 'Highly versatile' : healthScore >= 60 ? 'Well balanced' : 'Building essentials'}
            </p>
          </div>

          <div className="p-5 sm:p-6">
            <div className="flex items-center justify-between text-[#73736D] dark:text-[#A3A098] mb-2">
              <span className="text-xs font-medium">Distinct colors</span>
              <PieChart className="w-4 h-4 text-[#73736D] dark:text-[#A3A098]" />
            </div>
            <p className="text-3xl sm:text-4xl font-serif text-[#222321] dark:text-[#F2EFE9]">{colorCounts.length}</p>
            <p className="text-xs text-[#73736D] dark:text-[#A3A098] mt-1">Palettes cataloged</p>
          </div>

          <div className="p-5 sm:p-6">
            <div className="flex items-center justify-between text-[#73736D] dark:text-[#A3A098] mb-2">
              <span className="text-xs font-medium">Identified gaps</span>
              <Layers className="w-4 h-4 text-[#713D46] dark:text-[#B3747D]" />
            </div>
            <p className="text-3xl sm:text-4xl font-serif text-[#222321] dark:text-[#F2EFE9]">
              {data?.gaps ? data.gaps.length : 0}
            </p>
            <p className="text-xs text-[#73736D] dark:text-[#A3A098] mt-1">Opportunities to unlock fits</p>
          </div>
        </div>

        {/* Section 1: Formality & Readiness Spectrum */}
        <div className="p-5 sm:p-6 rounded-[3px] bg-white dark:bg-[#201E1B] border border-[#DEDDD7] dark:border-[#302E29] space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-[#713D46]" />
              <h2 className="text-lg font-serif text-[#222321] dark:text-[#F2EFE9]">
                Formality & Lifestyle Balance
              </h2>
            </div>
            <span className="text-[10px] font-sans uppercase tracking-[0.14em] text-[#73736D] dark:text-[#B3747D]">100% Total Wardrobe</span>
          </div>

          {/* Formality Progress Bar */}
          <div className="w-full h-3 rounded-[2px] overflow-hidden flex bg-[#EDEBE6] dark:bg-[#24221F] border border-[#DEDDD7] dark:border-[#302E29]">
            <div
              style={{ width: `${formalityScores.casual}%` }}
              className="bg-[#626B54] transition-all duration-500"
              title={`Casual: ${formalityScores.casual}%`}
            />
            <div
              style={{ width: `${formalityScores.smartCasual}%` }}
              className="bg-[#713D46] transition-all duration-500"
              title={`Smart Casual: ${formalityScores.smartCasual}%`}
            />
            <div
              style={{ width: `${formalityScores.formal}%` }}
              className="bg-[#222321] dark:bg-[#F2EFE9] transition-all duration-500"
              title={`Formal / Evening: ${formalityScores.formal}%`}
            />
          </div>

          <div className="grid grid-cols-3 gap-3 text-center pt-2">
            <div className="p-3.5 rounded-[2px] bg-[#EDEBE6] dark:bg-[#201E1B] border border-[#DEDDD7] dark:border-[#302E29]">
              <div className="flex items-center justify-center gap-1.5 mb-1">
                <span className="inline-block w-2 h-2 rounded-[1px] bg-[#626B54]" />
                <span className="text-[10px] font-sans uppercase tracking-[0.14em] text-[#73736D] dark:text-[#B3747D]">Casual</span>
              </div>
              <p className="text-xl font-serif text-[#222321] dark:text-[#F2EFE9]">
                {formalityScores.casual}%
              </p>
              <p className="text-[10px] font-sans text-[#73736D] dark:text-[#A3A098] mt-0.5">
                {formalityScores.counts.casual} pieces
              </p>
            </div>

            <div className="p-3.5 rounded-[2px] bg-[#EDEBE6] dark:bg-[#201E1B] border border-[#DEDDD7] dark:border-[#302E29]">
              <div className="flex items-center justify-center gap-1.5 mb-1">
                <span className="inline-block w-2 h-2 rounded-[1px] bg-[#713D46]" />
                <span className="text-[10px] font-sans uppercase tracking-[0.14em] text-[#73736D] dark:text-[#B3747D]">Smart Casual</span>
              </div>
              <p className="text-xl font-serif text-[#222321] dark:text-[#F2EFE9]">
                {formalityScores.smartCasual}%
              </p>
              <p className="text-[10px] font-sans text-[#73736D] dark:text-[#A3A098] mt-0.5">
                {formalityScores.counts.smartCasual} pieces
              </p>
            </div>

            <div className="p-3.5 rounded-[2px] bg-[#EDEBE6] dark:bg-[#201E1B] border border-[#DEDDD7] dark:border-[#302E29]">
              <div className="flex items-center justify-center gap-1.5 mb-1">
                <span className="inline-block w-2 h-2 rounded-[1px] bg-[#222321] dark:bg-[#F2EFE9]" />
                <span className="text-[10px] font-sans uppercase tracking-[0.14em] text-[#73736D] dark:text-[#B3747D]">Formal</span>
              </div>
              <p className="text-xl font-serif text-[#222321] dark:text-[#F2EFE9]">
                {formalityScores.formal}%
              </p>
              <p className="text-[10px] font-sans text-[#73736D] dark:text-[#A3A098] mt-0.5">
                {formalityScores.counts.formal} pieces
              </p>
            </div>
          </div>
        </div>

        {/* Section 2: Category Distribution & Color Breakdown */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {/* Categories */}
          <div className="p-5 sm:p-6 rounded-[3px] bg-white dark:bg-[#201E1B] border border-[#DEDDD7] dark:border-[#302E29] space-y-4">
            <h3 className="text-base font-serif text-[#222321] dark:text-[#F2EFE9]">
              Garment Categories
            </h3>
            <div className="space-y-3">
              {categoryCounts.length === 0 ? (
                <p className="text-xs font-sans uppercase tracking-[0.12em] text-[#73736D] py-4 text-center">
                  No accepted items in your wardrobe yet.
                </p>
              ) : (
                categoryCounts.map(([cat, count]) => {
                  const pct = Math.round((count / (activeItems.length || 1)) * 100);
                  return (
                    <div key={cat} className="space-y-1">
                      <div className="flex justify-between text-xs">
                        <span className="text-[#222321] dark:text-[#F2EFE9] capitalize font-sans">{cat}</span>
                        <span className="text-[#73736D] dark:text-[#A3A098] font-sans text-[10px]">
                          {count} ({pct}%)
                        </span>
                      </div>
                      <div className="w-full h-1.5 rounded-[1px] bg-[#EDEBE6] dark:bg-[#24221F] overflow-hidden">
                        <div
                          style={{ width: `${pct}%` }}
                          className="h-full bg-[#222321] dark:bg-[#F2EFE9] rounded-[1px]"
                        />
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Color Palettes */}
          <div className="p-5 sm:p-6 rounded-[3px] bg-white dark:bg-[#201E1B] border border-[#DEDDD7] dark:border-[#302E29] space-y-4">
            <h3 className="text-base font-serif text-[#222321] dark:text-[#F2EFE9]">
              Top Colors in Rotation
            </h3>
            <div className="space-y-3">
              {colorCounts.length === 0 ? (
                <p className="text-xs font-sans uppercase tracking-[0.12em] text-[#73736D] py-4 text-center">
                  No color data cataloged yet.
                </p>
              ) : (
                colorCounts.map(([color, count]) => {
                  const pct = Math.round((count / (activeItems.length || 1)) * 100);
                  return (
                    <div key={color} className="space-y-1">
                      <div className="flex justify-between text-xs">
                        <span className="text-[#222321] dark:text-[#F2EFE9] capitalize font-sans">{color}</span>
                        <span className="text-[#73736D] dark:text-[#A3A098] font-sans text-[10px]">
                          {count} ({pct}%)
                        </span>
                      </div>
                      <div className="w-full h-1.5 rounded-[1px] bg-[#EDEBE6] dark:bg-[#24221F] overflow-hidden">
                        <div
                          style={{ width: `${pct}%` }}
                          className="h-full bg-[#713D46] rounded-[1px]"
                        />
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>

        {/* Section 3: Occasion Readiness Matrix */}
        <div className="p-5 sm:p-6 rounded-[3px] bg-white dark:bg-[#201E1B] border border-[#DEDDD7] dark:border-[#302E29] space-y-4">
          <div className="flex items-center gap-2">
            <Calendar className="w-4 h-4 text-[#713D46]" />
            <h3 className="text-base font-serif text-[#222321] dark:text-[#F2EFE9]">
              Occasion Readiness
            </h3>
          </div>
          <p className="text-xs text-[#73736D] dark:text-[#A3A098]">
            How prepared your current inventory is to assemble cohesive outfits for common occasions:
          </p>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1">
            {[
              {
                occasion: 'Everyday / Casual',
                ready: activeItems.length >= 3,
                label: activeItems.length >= 3 ? 'Ready' : 'Incomplete',
              },
              {
                occasion: 'Office & Meetings',
                ready: formalityScores.counts.smartCasual + formalityScores.counts.formal >= 2,
                label:
                  formalityScores.counts.smartCasual + formalityScores.counts.formal >= 2
                    ? 'Ready'
                    : 'Needs Staples',
              },
              {
                occasion: 'Parties & Dates',
                ready: activeItems.some((i) => /chic|party|formal|dress/i.test((i.style || '') + (i.category || ''))),
                label: activeItems.some((i) => /chic|party|formal|dress/i.test((i.style || '') + (i.category || '')))
                  ? 'Ready'
                  : 'Needs Accent',
              },
              {
                occasion: 'Weddings & Festive',
                ready: activeItems.some((i) => /saree|lehenga|kurta|kurti|sherwani/i.test((i.category || '') + ((i as any).subcategory || ''))),
                label: activeItems.some((i) => /saree|lehenga|kurta|kurti|sherwani/i.test((i.category || '') + ((i as any).subcategory || '')))
                  ? 'Ready'
                  : 'Gap Detected',
              },
            ].map((item) => (
              <div
                key={item.occasion}
                className="p-3.5 rounded-[2px] bg-[#EDEBE6] dark:bg-[#201E1B] border border-[#DEDDD7] dark:border-[#302E29] flex flex-col justify-between"
              >
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs font-serif text-[#222321] dark:text-[#F2EFE9]">{item.occasion}</span>
                  {item.ready ? (
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                  ) : (
                    <AlertCircle className="w-3.5 h-3.5 text-[#626B54]" />
                  )}
                </div>
                <span
                  className={`text-[9px] font-sans uppercase tracking-[0.14em] px-2 py-0.5 rounded-[2px] inline-block self-start border ${
                    item.ready
                      ? 'bg-emerald-100 dark:bg-emerald-950/40 text-emerald-800 dark:text-emerald-300 border-emerald-300 dark:border-emerald-800/50'
                      : 'bg-[#626B54]/15 text-[#222321] dark:text-[#DEDDD7] border-[#626B54]/30'
                  }`}
                >
                  {item.label}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </AppShell>
  );
};
