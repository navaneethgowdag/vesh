import React, { useState, useEffect, useMemo } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  Layers,
  Calendar,
  CheckCircle2,
  AlertCircle,
  MessageSquare,
  ShoppingBag,
  Shirt,
  Award,
  PieChart,
  Sparkles,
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
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const initialTab = searchParams.get('tab') === 'gaps' ? 'gaps' : 'overview';
  const [activeSection, setActiveSection] = useState<'overview' | 'gaps'>(initialTab);
  const [data, setData] = useState<GapAnalysisData | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    const tabParam = searchParams.get('tab');
    if (tabParam === 'gaps') setActiveSection('gaps');
    else if (tabParam === 'overview') setActiveSection('overview');
  }, [searchParams]);

  const handleSectionChange = (sec: 'overview' | 'gaps') => {
    setActiveSection(sec);
    setSearchParams({ tab: sec }, { replace: true });
  };

  const loadInsights = async (force: boolean = false) => {
    setIsLoading(true);
    try {
      const res = await api.wardrobe.getGapAnalysis(force);
      setData(res);
    } catch (err: any) {
      showToast(err?.message || 'Could not load wardrobe insights', 'error');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadInsights();
    const onFocus = () => loadInsights(false);
    window.addEventListener('focus', onFocus);
    return () => window.removeEventListener('focus', onFocus);
  }, []);

  // Compute live metrics from accepted wardrobe inventory (matching WardrobeGapService)
  const activeItems = useMemo(
    () => wardrobe.filter((i) => Boolean(i.isFinalized ?? true) && !i.reviewRequired),
    [wardrobe]
  );
  const pendingReviewCount = useMemo(
    () => wardrobe.filter((i) => !Boolean(i.isFinalized ?? true) || i.reviewRequired).length,
    [wardrobe]
  );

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
      if (f < 0.45) casual++;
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
          description="Your wardrobe breakdown, palette balance, and missing staples."
          actions={
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => navigate('/ask-stylist')}
                icon={<MessageSquare className="w-4 h-4" />}
              >
                Ask Stylist
              </Button>
              <Button
                variant="primary"
                size="sm"
                onClick={() => navigate('/shopping-discovery')}
                icon={<ShoppingBag className="w-4 h-4" />}
              >
                Shopping Discovery
              </Button>
            </div>
          }
        />

        {/* Section Switcher: Overview | Wardrobe Gaps */}
        <div className="flex items-center gap-6 border-b border-[#DDD8CC] dark:border-[#343B36]">
          <button
            type="button"
            onClick={() => handleSectionChange('overview')}
            className={`py-3 text-sm font-medium border-b-2 -mb-px transition-colors cursor-pointer ${
              activeSection === 'overview'
                ? 'border-[#23483E] text-[#232923] dark:border-[#79A896] dark:text-[#F5F1E8]'
                : 'border-transparent text-[#656A63] dark:text-[#A3ABA5] hover:text-[#232923]'
            }`}
          >
            Wardrobe Overview
          </button>
          <button
            type="button"
            onClick={() => handleSectionChange('gaps')}
            className={`py-3 text-sm font-medium border-b-2 -mb-px transition-colors flex items-center gap-2 cursor-pointer ${
              activeSection === 'gaps'
                ? 'border-[#23483E] text-[#232923] dark:border-[#79A896] dark:text-[#F5F1E8]'
                : 'border-transparent text-[#656A63] dark:text-[#A3ABA5] hover:text-[#232923]'
            }`}
          >
            <span>Wardrobe Gaps</span>
            {data?.gaps && (
              <span className="px-2 py-0.5 rounded-[2px] text-xs bg-[#EBD386]/60 dark:bg-[#23483E] text-[#232923] dark:text-[#F5F1E8]">
                {data.gaps.length}
              </span>
            )}
          </button>
        </div>

        {activeSection === 'gaps' ? (
          <div className="space-y-5">
            {isLoading ? (
              <div className="space-y-4">
                {[1, 2].map((n) => (
                  <div
                    key={n}
                    className="p-6 rounded-[4px] bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] h-36 animate-pulse"
                  />
                ))}
              </div>
            ) : !data?.gaps || data.gaps.length === 0 ? (
              <div className="p-10 text-center bg-white dark:bg-[#1F2421] rounded-[4px] border border-[#DDD8CC] dark:border-[#343B36] space-y-2">
                <CheckCircle2 className="w-9 h-9 text-[#23483E] dark:text-[#79A896] mx-auto" />
                <h2 className="text-lg font-sans font-semibold text-[#232923] dark:text-[#F5F1E8]">
                  Your wardrobe is well balanced
                </h2>
                <p className="text-sm text-[#656A63] dark:text-[#A3ABA5] max-w-md mx-auto">
                  You have the essentials needed to build outfits across your everyday and scheduled occasions.
                </p>
              </div>
            ) : (
              data.gaps.map((gap, idx) => (
                <article
                  key={`${gap.category}-${idx}`}
                  className="p-5 sm:p-6 rounded-[4px] bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] space-y-4"
                >
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-lg font-sans font-semibold text-[#232923] dark:text-[#F5F1E8]">
                          {gap.title}
                        </h3>
                        <span
                          className={`px-2.5 py-0.5 rounded-[2px] text-xs font-medium ${
                            gap.priority === 'High'
                              ? 'bg-[#C96C4B]/20 text-[#9B4326] dark:text-[#E3B29D]'
                              : gap.priority === 'Medium'
                                ? 'bg-[#EBD386]/50 text-[#232923] dark:text-[#EBD386]'
                                : 'bg-[#A3B8CE]/35 text-[#232923] dark:text-[#A3B8CE]'
                          }`}
                        >
                          {gap.priority} priority
                        </span>
                      </div>
                      <p className="text-xs text-[#656A63] dark:text-[#A3ABA5]">{gap.category}</p>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() =>
                          navigate(
                            `/ask-stylist?prompt=${encodeURIComponent(
                              `How does "${gap.title}" help my wardrobe and what should I look for?`
                            )}`
                          )
                        }
                        icon={<MessageSquare className="w-3.5 h-3.5" />}
                      >
                        Ask Stylist
                      </Button>
                      <Button
                        variant="primary"
                        size="sm"
                        onClick={() => navigate('/shopping-discovery')}
                        icon={<ShoppingBag className="w-3.5 h-3.5" />}
                      >
                        Find Matches
                      </Button>
                    </div>
                  </div>

                  <p className="text-sm text-[#232923] dark:text-[#F5F1E8] leading-relaxed">
                    {gap.reason}
                  </p>

                  {gap.evidence && (
                    <div className="p-3.5 rounded-[3px] bg-[#EFEAE0] dark:bg-[#262C28] text-xs text-[#656A63] dark:text-[#A3ABA5]">
                      <span className="font-semibold text-[#232923] dark:text-[#F5F1E8]">
                        Wardrobe evidence:{' '}
                      </span>
                      {gap.evidence}
                    </div>
                  )}

                  {gap.suggested_garments && gap.suggested_garments.length > 0 && (
                    <div className="flex flex-wrap items-center gap-2">
                      {gap.suggested_garments.map((s, sIdx) => (
                        <span
                          key={sIdx}
                          className="text-xs px-2.5 py-1 rounded-[2px] bg-[#DCE7E2]/60 dark:bg-[#23483E]/40 text-[#232923] dark:text-[#F5F1E8]"
                        >
                          {s}
                        </span>
                      ))}
                    </div>
                  )}
                </article>
              ))
            )}
          </div>
        ) : (
        <>

        {/* Editorial Summary Strip */}
        <div className="grid grid-cols-2 md:grid-cols-4 bg-white dark:bg-[#1F2421] border-y border-[#DDD8CC] dark:border-[#343B36] divide-y md:divide-y-0 md:divide-x divide-[#DDD8CC] dark:divide-[#343B36]">
          <div className="p-5 sm:p-6 bg-[#EBD386]/35 dark:bg-[#2C2819]">
            <div className="flex items-center justify-between text-[#656A63] dark:text-[#A3ABA5] mb-2">
              <span className="text-xs font-medium">Cataloged pieces</span>
              <Shirt className="w-4 h-4 text-[#23483E] dark:text-[#EBD386]" />
            </div>
            <p className="text-3xl sm:text-4xl font-serif text-[#232923] dark:text-[#F5F1E8]">{activeItems.length}</p>
            <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] mt-1">
              {pendingReviewCount > 0 ? `${pendingReviewCount} pending review` : 'All accepted'}
            </p>
          </div>

          <div className="p-5 sm:p-6 bg-[#DCE7E2]/60 dark:bg-[#192822]">
            <div className="flex items-center justify-between text-[#656A63] dark:text-[#A3ABA5] mb-2">
              <span className="text-xs font-medium">Wardrobe health</span>
              <Award className="w-4 h-4 text-[#23483E] dark:text-[#79A896]" />
            </div>
            <p className="text-3xl sm:text-4xl font-serif text-[#232923] dark:text-[#F5F1E8]">
              {healthScore} <span className="text-sm font-sans text-[#656A63] dark:text-[#A3ABA5]">/ 100</span>
            </p>
            <p className="text-xs text-[#23483E] dark:text-[#79A896] mt-1 font-medium">
              {healthScore >= 80 ? 'Highly versatile' : healthScore >= 60 ? 'Well balanced' : 'Building essentials'}
            </p>
          </div>

          <div className="p-5 sm:p-6 bg-[#A3B8CE]/35 dark:bg-[#1E252D]">
            <div className="flex items-center justify-between text-[#656A63] dark:text-[#A3ABA5] mb-2">
              <span className="text-xs font-medium">Distinct colors</span>
              <PieChart className="w-4 h-4 text-[#23483E] dark:text-[#A3B8CE]" />
            </div>
            <p className="text-3xl sm:text-4xl font-serif text-[#232923] dark:text-[#F5F1E8]">{colorCounts.length}</p>
            <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] mt-1">Palettes cataloged</p>
          </div>

          <div className="p-5 sm:p-6 bg-[#E3B29D]/35 dark:bg-[#2D211C]">
            <div className="flex items-center justify-between text-[#656A63] dark:text-[#A3ABA5] mb-2">
              <span className="text-xs font-medium">Identified gaps</span>
              <Layers className="w-4 h-4 text-[#C96C4B] dark:text-[#E3B29D]" />
            </div>
            <p className="text-3xl sm:text-4xl font-serif text-[#232923] dark:text-[#F5F1E8]">
              {data?.gaps ? data.gaps.length : 0}
            </p>
            <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] mt-1">Opportunities to unlock fits</p>
          </div>
        </div>

        {/* Section 1: Formality & Readiness Spectrum */}
        <div className="p-5 sm:p-6 rounded-[3px] bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-[#23483E]" />
              <h2 className="text-lg font-serif text-[#232923] dark:text-[#F5F1E8]">
                Formality & Lifestyle Balance
              </h2>
            </div>
            <span className="text-[10px] font-sans uppercase tracking-[0.14em] text-[#656A63] dark:text-[#79A896]">100% Total Wardrobe</span>
          </div>

          {/* Formality Progress Bar */}
          <div className="w-full h-3 rounded-[2px] overflow-hidden flex bg-[#EFEAE0] dark:bg-[#262C28] border border-[#DDD8CC] dark:border-[#343B36]">
            <div
              style={{ width: `${formalityScores.casual}%` }}
              className="bg-[#EBD386] transition-all duration-500"
              title={`Casual: ${formalityScores.casual}%`}
            />
            <div
              style={{ width: `${formalityScores.smartCasual}%` }}
              className="bg-[#A3B8CE] transition-all duration-500"
              title={`Smart Casual: ${formalityScores.smartCasual}%`}
            />
            <div
              style={{ width: `${formalityScores.formal}%` }}
              className="bg-[#C96C4B] transition-all duration-500"
              title={`Formal / Evening: ${formalityScores.formal}%`}
            />
          </div>

          <div className="grid grid-cols-3 gap-3 text-center pt-2">
            <div className="p-3.5 rounded-[2px] bg-[#EBD386]/30 dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36]">
              <div className="flex items-center justify-center gap-1.5 mb-1">
                <span className="inline-block w-2 h-2 rounded-[1px] bg-[#EBD386]" />
                <span className="text-[10px] font-sans uppercase tracking-[0.14em] text-[#656A63] dark:text-[#79A896]">Casual</span>
              </div>
              <p className="text-xl font-serif text-[#232923] dark:text-[#F5F1E8]">
                {formalityScores.casual}%
              </p>
              <p className="text-[10px] font-sans text-[#656A63] dark:text-[#A3ABA5] mt-0.5">
                {formalityScores.counts.casual} pieces
              </p>
            </div>

            <div className="p-3.5 rounded-[2px] bg-[#EFEAE0] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36]">
              <div className="flex items-center justify-center gap-1.5 mb-1">
                <span className="inline-block w-2 h-2 rounded-[1px] bg-[#23483E]" />
                <span className="text-[10px] font-sans uppercase tracking-[0.14em] text-[#656A63] dark:text-[#79A896]">Smart Casual</span>
              </div>
              <p className="text-xl font-serif text-[#232923] dark:text-[#F5F1E8]">
                {formalityScores.smartCasual}%
              </p>
              <p className="text-[10px] font-sans text-[#656A63] dark:text-[#A3ABA5] mt-0.5">
                {formalityScores.counts.smartCasual} pieces
              </p>
            </div>

            <div className="p-3.5 rounded-[2px] bg-[#EFEAE0] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36]">
              <div className="flex items-center justify-center gap-1.5 mb-1">
                <span className="inline-block w-2 h-2 rounded-[1px] bg-[#232923] dark:bg-[#F5F1E8]" />
                <span className="text-[10px] font-sans uppercase tracking-[0.14em] text-[#656A63] dark:text-[#79A896]">Formal</span>
              </div>
              <p className="text-xl font-serif text-[#232923] dark:text-[#F5F1E8]">
                {formalityScores.formal}%
              </p>
              <p className="text-[10px] font-sans text-[#656A63] dark:text-[#A3ABA5] mt-0.5">
                {formalityScores.counts.formal} pieces
              </p>
            </div>
          </div>
        </div>

        {/* Section 2: Category Distribution & Color Breakdown */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {/* Categories */}
          <div className="p-5 sm:p-6 rounded-[3px] bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] space-y-4">
            <h3 className="text-base font-serif text-[#232923] dark:text-[#F5F1E8]">
              Garment Categories
            </h3>
            <div className="space-y-3">
              {categoryCounts.length === 0 ? (
                <p className="text-xs font-sans uppercase tracking-[0.12em] text-[#656A63] py-4 text-center">
                  No accepted items in your wardrobe yet.
                </p>
              ) : (
                categoryCounts.map(([cat, count]) => {
                  const pct = Math.round((count / (activeItems.length || 1)) * 100);
                  return (
                    <div key={cat} className="space-y-1">
                      <div className="flex justify-between text-xs">
                        <span className="text-[#232923] dark:text-[#F5F1E8] capitalize font-sans">{cat}</span>
                        <span className="text-[#656A63] dark:text-[#A3ABA5] font-sans text-[10px]">
                          {count} ({pct}%)
                        </span>
                      </div>
                      <div className="w-full h-1.5 rounded-[1px] bg-[#EFEAE0] dark:bg-[#262C28] overflow-hidden">
                        <div
                          style={{ width: `${pct}%` }}
                          className="h-full bg-[#232923] dark:bg-[#F5F1E8] rounded-[1px]"
                        />
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Color Palettes */}
          <div className="p-5 sm:p-6 rounded-[3px] bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] space-y-4">
            <h3 className="text-base font-serif text-[#232923] dark:text-[#F5F1E8]">
              Top Colors in Rotation
            </h3>
            <div className="space-y-3">
              {colorCounts.length === 0 ? (
                <p className="text-xs font-sans uppercase tracking-[0.12em] text-[#656A63] py-4 text-center">
                  No color data cataloged yet.
                </p>
              ) : (
                colorCounts.map(([color, count]) => {
                  const pct = Math.round((count / (activeItems.length || 1)) * 100);
                  return (
                    <div key={color} className="space-y-1">
                      <div className="flex justify-between text-xs">
                        <span className="text-[#232923] dark:text-[#F5F1E8] capitalize font-sans">{color}</span>
                        <span className="text-[#656A63] dark:text-[#A3ABA5] font-sans text-[10px]">
                          {count} ({pct}%)
                        </span>
                      </div>
                      <div className="w-full h-1.5 rounded-[1px] bg-[#EFEAE0] dark:bg-[#262C28] overflow-hidden">
                        <div
                          style={{ width: `${pct}%` }}
                          className="h-full bg-[#23483E] rounded-[1px]"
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
        <div className="p-5 sm:p-6 rounded-[3px] bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] space-y-4">
          <div className="flex items-center gap-2">
            <Calendar className="w-4 h-4 text-[#23483E]" />
            <h3 className="text-base font-serif text-[#232923] dark:text-[#F5F1E8]">
              Occasion Readiness
            </h3>
          </div>
          <p className="text-xs text-[#656A63] dark:text-[#A3ABA5]">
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
                className="p-3.5 rounded-[2px] bg-[#EFEAE0] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] flex flex-col justify-between"
              >
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs font-serif text-[#232923] dark:text-[#F5F1E8]">{item.occasion}</span>
                  {item.ready ? (
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                  ) : (
                    <AlertCircle className="w-3.5 h-3.5 text-[#23483E]" />
                  )}
                </div>
                <span
                  className={`text-[9px] font-sans uppercase tracking-[0.14em] px-2 py-0.5 rounded-[2px] inline-block self-start border ${
                    item.ready
                      ? 'bg-emerald-100 dark:bg-emerald-950/40 text-emerald-800 dark:text-emerald-300 border-emerald-300 dark:border-emerald-800/50'
                      : 'bg-[#23483E]/15 text-[#232923] dark:text-[#DDD8CC] border-[#23483E]/30'
                  }`}
                >
                  {item.label}
                </span>
              </div>
            ))}
          </div>
        </div>
        </>
        )}
      </div>
    </AppShell>
  );
};
