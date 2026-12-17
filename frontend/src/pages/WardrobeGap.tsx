import React, { useState, useEffect, useCallback, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  RefreshCw,
  AlertTriangle,
  CheckCircle,
  Shirt,
  Layers,
  Calendar,
  Palette,
  TrendingUp,
  ArrowRight,
  ShieldCheck,
  Tag,
  Info,
  ExternalLink,
  Bookmark,
  Check,
  EyeOff,
  AlertCircle,
  ShoppingBag,
  Star,
  MessageSquare,
  Send,
  BookOpen,
  Link as LinkIcon,
  HelpCircle,
  CornerDownRight,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { EditorialPageHeader } from '../components/editorial/EditorialPageHeader';
import { WardrobeLoader, AtelierSpinner } from '../components/ui/LuxuryPageLoader';
import { TailorBirdMark } from '../components/brand/TailorBirdLogo';
import { Button } from '../components/ui/Button';
import { useApp } from '../context/AppContext';
import { api } from '../services/api';
import { WardrobeGapAnalysis, WardrobeGapItem, AskTailorBirdResponse, StructuredStylistReply } from '../types';
import { cn } from '../utils/cn';

interface ShoppingProduct {
  id: string;
  title: string;
  brand: string;
  merchant: string;
  price: number;
  currency: string;
  image_url: string;
  product_url: string;
  category: string;
  color?: string;
  rating?: number;
  review_count?: number;
  budget_tier?: string;
  gap_id?: string;
  match_reason: string;
  is_saved: boolean;
  is_trending?: boolean;
}

interface ChatMessage {
  id: string;
  sender: 'user' | 'tailorbird';
  text: string;
  structured_reply?: StructuredStylistReply | null;
  security_blocked?: boolean;
  citations?: string[];
  suggested_pairings?: string[];
  related_gaps?: string[];
  suggested_followups?: string[];
  provider?: string;
}

export const WardrobeGap: React.FC = () => {
  const { showToast } = useApp();
  const navigate = useNavigate();

  const [analysis, setAnalysis] = useState<WardrobeGapAnalysis | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [refreshing, setRefreshing] = useState<boolean>(false);

  // Shopping Recommendations & Trending State
  const [shoppingRecs, setShoppingRecs] = useState<ShoppingProduct[]>([]);
  const [providerStatus, setProviderStatus] = useState<any>(null);

  // Active view tab: Gaps vs Assistant vs Shopping
  const [activeTab, setActiveTab] = useState<'gaps' | 'assistant' | 'shopping'>('gaps');

  // Conversational Assistant State (Ask TailorBird)
  const [queryInput, setQueryInput] = useState<string>('');
  const [asking, setAsking] = useState<boolean>(false);
  const chatEndRef = useRef<HTMLDivElement | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 'welcome',
      sender: 'tailorbird',
      text: "Hi! I'm your Wardrobe Architect. Ask me what to add next, how to pair your existing clothes, or how to balance your closet.",
      suggested_followups: [
        'What should I buy next?',
        'Build a hybrid work capsule',
        'Which colors balance my closet?',
      ],
    },
  ]);

  useEffect(() => {
    if (activeTab === 'assistant') {
      chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  }, [messages, asking, activeTab]);

  const loadData = useCallback(async (force: boolean = false) => {
    if (force) setRefreshing(true);
    else setLoading(true);

    try {
      const [gapData, shopData] = await Promise.all([
        api.wardrobeGap.getAnalysis(force),
        api.wardrobeGap.getShoppingRecommendations(8),
      ]);

      setAnalysis(gapData);
      if (shopData) {
        setShoppingRecs(shopData.recommendations || []);
        setProviderStatus(shopData.provider_status || null);
      }

      if (force) {
        showToast('Wardrobe gap & shopping analysis refreshed!', 'success');
      }
    } catch (err: any) {
      console.error('Failed to load wardrobe gap analysis:', err);
      showToast('Could not load complete wardrobe gap data', 'error');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [showToast]);

  useEffect(() => {
    loadData(false);
  }, [loadData]);

  // Handle Ask TailorBird Conversational Query
  const handleAsk = async (queryText?: string) => {
    const textToSend = queryText || queryInput;
    if (!textToSend || !textToSend.trim()) return;

    const trimmed = textToSend.trim();
    const userMsgId = `user_${Date.now()}`;

    // Add user message to conversation
    setMessages((prev) => [
      ...prev,
      { id: userMsgId, sender: 'user', text: trimmed },
    ]);
    setQueryInput('');
    setAsking(true);

    try {
      const response: AskTailorBirdResponse = await api.wardrobeGap.askTailorBird(trimmed);
      const botMsgId = `tb_${Date.now()}`;

      setMessages((prev) => [
        ...prev,
        {
          id: botMsgId,
          sender: 'tailorbird',
          text: response.answer,
          structured_reply: response.structured_reply || null,
          security_blocked: Boolean(response.security_blocked),
          citations: response.citations,
          suggested_pairings: response.suggested_pairings,
          related_gaps: response.related_gaps,
          suggested_followups: response.suggested_followups,
          provider: response.provider,
        },
      ]);
    } catch (err: any) {
      console.error('Error asking TailorBird assistant:', err);
      showToast('Failed to consult stylist assistant', 'error');
      setMessages((prev) => [
        ...prev,
        {
          id: `err_${Date.now()}`,
          sender: 'tailorbird',
          text: 'I encountered an issue consulting the fashion knowledge archive. Please verify your connection or try again.',
        },
      ]);
    } finally {
      setAsking(false);
    }
  };

  const handleInquireAboutGap = (gap: WardrobeGapItem) => {
    const query = `How should I address the gap: "${gap.title}" and pair it with my current wardrobe?`;
    setActiveTab('assistant');
    handleAsk(query);
  };

  // Product Actions
  const handleSaveProduct = async (prod: ShoppingProduct) => {
    try {
      await api.wardrobeGap.saveProduct(prod.id);
      setShoppingRecs((prev) =>
        prev.map((p) => (p.id === prod.id ? { ...p, is_saved: true } : p))
      );
      showToast(`Saved "${prod.title}" to your wishlist.`, 'success');
    } catch {
      showToast('Could not save product', 'info');
    }
  };

  const handleDismissProduct = async (prod: ShoppingProduct) => {
    try {
      await api.wardrobeGap.dismissProduct(prod.id);
      setShoppingRecs((prev) => prev.filter((p) => p.id !== prod.id));
      showToast('Recommendation dismissed.', 'info');
    } catch {
      showToast('Failed to dismiss item', 'info');
    }
  };

  const handleAlreadyOwn = async (prod: ShoppingProduct) => {
    try {
      await api.wardrobeGap.markAlreadyOwned(prod.id, prod.category);
      setShoppingRecs((prev) => prev.filter((p) => p.id !== prod.id));
      showToast('Noted! Recorded that you already own a piece like this.', 'success');
    } catch {
      showToast('Could not update preference', 'info');
    }
  };

  const priorityBadge = (priority: string) => {
    switch (priority) {
      case 'High':
        return (
          <span className="px-2.5 py-0.5 rounded-[2px] text-[9px] font-sans uppercase tracking-[0.14em] bg-[#713D46]/15 text-[#713D46] dark:text-[#B3747D] border border-[#713D46]/30">
            High Priority
          </span>
        );
      case 'Medium':
        return (
          <span className="px-2.5 py-0.5 rounded-[2px] text-[9px] font-sans uppercase tracking-[0.14em] bg-[#626B54]/20 text-[#222321] dark:text-[#DEDDD7] border border-[#626B54]/40">
            Medium Priority
          </span>
        );
      default:
        return (
          <span className="px-2.5 py-0.5 rounded-[2px] text-[9px] font-sans uppercase tracking-[0.14em] bg-[#73736D]/15 text-[#73736D] dark:text-[#B3747D] border border-[#73736D]/30">
            Low Priority
          </span>
        );
    }
  };

  return (
    <AppShell>
      <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-8 select-none space-y-6 pb-20">
        {/* Page Header */}
        <EditorialPageHeader
          title="Wardrobe"
          italicTitle="Gaps"
          description="See which missing essentials unlock the most new outfits with clothes you already own."
          actions={
            <Button
              onClick={() => loadData(true)}
              isLoading={refreshing}
              variant="outline"
              className="rounded-[2px] font-sans text-[10px] uppercase tracking-[0.14em] border-[#DEDDD7] dark:border-[#302E29] flex items-center gap-2 cursor-pointer"
            >
              <RefreshCw className={cn('w-3.5 h-3.5', refreshing && 'animate-spin')} />
              <span>Refresh Analysis</span>
            </Button>
          }
        />

        {/* Navigation Tabs */}
        <div className="flex items-center gap-1.5 p-1 rounded-[2px] bg-white dark:bg-[#201E1B] border border-[#DEDDD7] dark:border-[#302E29] text-xs overflow-x-auto hide-scrollbar">
          <button
            onClick={() => setActiveTab('gaps')}
            className={`px-4 py-2 rounded-[2px] text-[10px] font-sans uppercase tracking-[0.14em] transition-all flex items-center gap-2 cursor-pointer ${
              activeTab === 'gaps'
                ? 'bg-[#222321] text-[#F2EFE9] dark:bg-[#F2EFE9] dark:text-[#222321] font-semibold'
                : 'text-[#73736D] hover:text-[#222321] dark:hover:text-[#F2EFE9]'
            }`}
          >
            <Layers className="w-3.5 h-3.5" />
            <span>Identified Gaps ({analysis?.gaps.length || 0})</span>
          </button>

          <button
            onClick={() => setActiveTab('assistant')}
            className={`px-4 py-2 rounded-[2px] text-[10px] font-sans uppercase tracking-[0.14em] transition-all flex items-center gap-2 cursor-pointer ${
              activeTab === 'assistant'
                ? 'bg-[#222321] text-[#F2EFE9] dark:bg-[#F2EFE9] dark:text-[#222321] font-semibold'
                : 'text-[#73736D] hover:text-[#222321] dark:hover:text-[#F2EFE9]'
            }`}
          >
            <MessageSquare className="w-3.5 h-3.5 text-[#713D46] dark:text-[#B3747D]" />
            <span>Ask Stylist</span>
          </button>

          <button
            onClick={() => setActiveTab('shopping')}
            className={`px-4 py-2 rounded-[2px] text-[10px] font-sans uppercase tracking-[0.14em] transition-all flex items-center gap-2 cursor-pointer ${
              activeTab === 'shopping'
                ? 'bg-[#222321] text-[#F2EFE9] dark:bg-[#F2EFE9] dark:text-[#222321] font-semibold'
                : 'text-[#73736D] hover:text-[#222321] dark:hover:text-[#F2EFE9]'
            }`}
          >
            <ShoppingBag className="w-3.5 h-3.5" />
            <span>Shopping Discovery {shoppingRecs.length > 0 ? `(${shoppingRecs.length})` : ''}</span>
          </button>
        </div>

        {/* Loading State */}
        {loading ? (
          <WardrobeLoader
            title="Checking Wardrobe Balance"
            subtitle="Finding gaps and new outfit combinations."
          />
        ) : (
          <>
            {/* ------------------------------------------------------------- */}
            {/* TAB 1: IDENTIFIED WARDROBE GAPS */}
            {/* ------------------------------------------------------------- */}
            {activeTab === 'gaps' && (
              <div className="space-y-6">
                {/* Overview Stats Cards */}
                {analysis && (
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-3.5">
                    <div className="bg-white dark:bg-[#201E1B] rounded-[3px] p-4 border border-[#DEDDD7] dark:border-[#302E29]">
                      <span className="text-[10px] font-sans uppercase tracking-[0.14em] text-[#73736D] dark:text-[#B3747D] block">
                        Total Accepted Pieces
                      </span>
                      <div className="text-2xl font-serif text-[#222321] dark:text-[#F2EFE9] mt-1">
                        {analysis.total_items}
                      </div>
                      <span className="text-[10px] text-[#73736D] dark:text-[#A3A098] font-sans uppercase tracking-[0.1em] mt-0.5 block">
                        active in closet
                      </span>
                    </div>

                    <div className="bg-white dark:bg-[#201E1B] rounded-[3px] p-4 border border-[#DEDDD7] dark:border-[#302E29]">
                      <span className="text-[10px] font-sans uppercase tracking-[0.14em] text-[#73736D] dark:text-[#B3747D] block">
                        Identified Gaps
                      </span>
                      <div className="text-2xl font-serif text-[#222321] dark:text-[#F2EFE9] mt-1">
                        {analysis.gaps.length}
                      </div>
                      <span className="text-[10px] text-[#73736D] dark:text-[#A3A098] font-sans uppercase tracking-[0.1em] mt-0.5 block">
                        {analysis.gaps.length === 0 ? 'Optimal versatility' : 'Actionable recommendations'}
                      </span>
                    </div>

                    <div className="bg-white dark:bg-[#201E1B] rounded-[3px] p-4 border border-[#DEDDD7] dark:border-[#302E29]">
                      <span className="text-[10px] font-sans uppercase tracking-[0.14em] text-[#73736D] dark:text-[#B3747D] block">
                        Palette Tone
                      </span>
                      <div className="text-sm font-serif text-[#222321] dark:text-[#F2EFE9] mt-2 truncate">
                        {analysis.color_distribution.neutrals} Neutrals / {analysis.color_distribution.accents} Accents
                      </div>
                      <span className="text-[10px] text-[#73736D] dark:text-[#A3A098] font-sans uppercase tracking-[0.1em] mt-0.5 block">
                        CIELAB harmony balance
                      </span>
                    </div>

                    <div className="bg-white dark:bg-[#201E1B] rounded-[3px] p-4 border border-[#DEDDD7] dark:border-[#302E29]">
                      <span className="text-[10px] font-sans uppercase tracking-[0.14em] text-[#73736D] dark:text-[#B3747D] block">
                        Formality Balance
                      </span>
                      <div className="text-sm font-serif text-[#222321] dark:text-[#F2EFE9] mt-2 truncate">
                        {analysis.formality_distribution.casual} Casual / {analysis.formality_distribution.formal} Formal
                      </div>
                      <span className="text-[10px] text-[#73736D] dark:text-[#A3A098] font-sans uppercase tracking-[0.1em] mt-0.5 block">
                        +{analysis.formality_distribution.smart_casual} Smart Casual
                      </span>
                    </div>
                  </div>
                )}

                {/* Gaps List */}
                {analysis?.gaps.length === 0 ? (
                  <div className="p-8 text-center bg-white dark:bg-[#201E1B] rounded-[3px] border border-[#DEDDD7] dark:border-[#302E29]">
                    <CheckCircle className="w-10 h-10 text-emerald-500 mx-auto mb-2" />
                    <h3 className="text-base font-serif text-[#222321] dark:text-[#F2EFE9]">
                      Your Wardrobe is Exceptionally Balanced!
                    </h3>
                    <p className="text-xs text-[#73736D] dark:text-[#A3A098] mt-1 max-w-sm mx-auto">
                      You have sufficient tops, bottoms, layers, and formal staples to cover all everyday and scheduled occasions.
                    </p>
                  </div>
                ) : (
                  <div className="space-y-4">
                    {analysis?.gaps.map((gap: WardrobeGapItem, idx: number) => (
                      <div
                        key={gap.gap_id || idx}
                        className="bg-white dark:bg-[#201E1B] rounded-[3px] p-6 border border-[#DEDDD7] dark:border-[#302E29] transition-colors hover:border-[#713D46] space-y-4"
                      >
                        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                          <div className="flex items-center gap-3">
                            <div className="w-8 h-8 rounded-[2px] bg-[#EDEBE6] dark:bg-[#24221F] text-[#713D46] dark:text-[#B3747D] border border-[#DEDDD7] dark:border-[#302E29] flex items-center justify-center font-sans text-xs font-semibold">
                              0{idx + 1}
                            </div>
                            <div>
                              <h3 className="text-base font-serif text-[#222321] dark:text-[#F2EFE9]">
                                {gap.title}
                              </h3>
                              <div className="flex items-center gap-2 flex-wrap">
                                <span className="text-[10px] font-sans uppercase tracking-[0.14em] text-[#73736D]">{gap.category}</span>
                                {gap.budget_suitability && (
                                  <span className="text-[9px] font-sans px-2 py-0.5 rounded-[2px] bg-[#EDEBE6] dark:bg-[#24221F] text-[#222321] dark:text-[#DEDDD7] border border-[#DEDDD7] dark:border-[#302E29]">
                                    {gap.budget_suitability}
                                  </span>
                                )}
                              </div>
                            </div>
                          </div>
                          <div className="flex items-center gap-2">
                            {priorityBadge(gap.priority)}
                            <button
                              onClick={() => handleInquireAboutGap(gap)}
                              title="Ask TailorBird Assistant about this gap"
                              className="px-2.5 py-1 rounded-[2px] bg-[#EDEBE6] dark:bg-[#24221F] hover:bg-[#713D46] hover:text-white dark:hover:bg-[#713D46] text-[#713D46] dark:text-[#B3747D] border border-[#DEDDD7] dark:border-[#302E29] text-[10px] font-sans uppercase tracking-[0.12em] flex items-center gap-1 transition-colors cursor-pointer"
                            >
                              <MessageSquare className="w-3 h-3" />
                              <span>Ask Stylist</span>
                            </button>
                          </div>
                        </div>

                        <p className="text-xs sm:text-sm text-[#222321] dark:text-[#F2EFE9] leading-relaxed">
                          {gap.reason}
                        </p>

                        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                          {/* Evidence */}
                          <div className="p-3.5 rounded-[2px] bg-[#EDEBE6] dark:bg-[#201E1B] text-[#73736D] dark:text-[#A3A098] border border-[#DEDDD7] dark:border-[#302E29]">
                            <strong className="text-[#222321] dark:text-[#F2EFE9] font-serif block mb-1">Wardrobe Evidence</strong>
                            {gap.evidence}
                            {gap.existing_coverage && (
                              <div className="mt-1 text-[10px] font-sans text-[#713D46] dark:text-[#B3747D]">
                                Coverage: {gap.existing_coverage}
                              </div>
                            )}
                          </div>

                          {/* Potential Combinations */}
                          <div className="p-3.5 rounded-[2px] bg-[#EDEBE6] dark:bg-[#201E1B] text-[#73736D] dark:text-[#A3A098] border border-[#DEDDD7] dark:border-[#302E29]">
                            <strong className="text-[#222321] dark:text-[#F2EFE9] font-serif block mb-1">Pairings With Your Owned Pieces</strong>
                            {gap.potential_combinations && gap.potential_combinations.length > 0 ? (
                              <ul className="space-y-1">
                                {gap.potential_combinations.map((combo, cIdx) => (
                                  <li key={cIdx} className="flex items-start gap-1.5 text-[11px] text-[#222321] dark:text-[#F2EFE9]">
                                    <CornerDownRight className="w-3 h-3 mt-0.5 text-[#713D46] shrink-0" />
                                    <span>{combo}</span>
                                  </li>
                                ))}
                              </ul>
                            ) : (
                              <span className="text-[11px]">Unlocks multiple pairings across your active rotation.</span>
                            )}
                          </div>
                        </div>

                        {/* Recommended Colors & Styles */}
                        <div className="flex flex-wrap items-center gap-3 pt-1 text-xs">
                          {gap.recommended_colors && gap.recommended_colors.length > 0 && (
                            <div className="flex items-center gap-1.5 flex-wrap">
                              <span className="font-sans text-[9px] uppercase tracking-[0.14em] text-[#73736D]">Recommended Hues:</span>
                              {gap.recommended_colors.map((c) => (
                                <span key={c} className="px-2 py-0.5 rounded-[2px] bg-white dark:bg-[#201E1B] border border-[#DEDDD7] dark:border-[#302E29] text-[10px] font-sans text-[#222321] dark:text-[#F2EFE9]">
                                  {c}
                                </span>
                              ))}
                            </div>
                          )}

                          {gap.suggested_garments && gap.suggested_garments.length > 0 && (
                            <div className="flex items-center gap-1.5 flex-wrap">
                              <span className="font-sans text-[9px] uppercase tracking-[0.14em] text-[#73736D]">Target Staples:</span>
                              {gap.suggested_garments.slice(0, 3).map((g, gIdx) => (
                                <span key={gIdx} className="px-2 py-0.5 rounded-[2px] bg-white dark:bg-[#201E1B] border border-[#DEDDD7] dark:border-[#302E29] text-[10px] font-sans text-[#222321] dark:text-[#F2EFE9]">
                                  {g}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>

                        {/* Citations */}
                        {gap.citations && gap.citations.length > 0 && (
                          <div className="pt-2 border-t border-[#DEDDD7] dark:border-[#302E29] flex items-center gap-2 flex-wrap text-[10px] text-[#73736D] dark:text-[#A3A098]">
                            <BookOpen className="w-3 h-3 text-[#713D46] shrink-0" />
                            <span className="font-sans uppercase tracking-[0.1em]">Knowledge Basis:</span>
                            {gap.citations.map((cite, cIdx) => (
                              <span key={cIdx} className="italic text-[#222321] dark:text-[#DEDDD7]">
                                {cite}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* ------------------------------------------------------------- */}
            {/* TAB 2: ASK TAILORBIRD (REDESIGNED STYLIST CHATBOT)             */}
            {/* ------------------------------------------------------------- */}
            {activeTab === 'assistant' && (
              <div className="rounded-[4px] bg-white dark:bg-[#201E1B] border border-[#DEDDD7] dark:border-[#302E29] shadow-xs flex flex-col h-[70vh] min-h-[480px] max-h-[680px] overflow-hidden">
                {/* Chat Header */}
                <div className="px-4 sm:px-5 py-3.5 border-b border-[#DEDDD7] dark:border-[#302E29] bg-[#EDEBE6] dark:bg-[#201E1B] flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <TailorBirdMark size={32} variant="badge" />
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <h3 className="font-sans text-base font-bold text-[#222321] dark:text-[#F2EFE9] truncate">
                          Wardrobe Assistant
                        </h3>
                        <span className="w-2 h-2 rounded-full bg-emerald-500 shrink-0" title="Online" />
                      </div>
                      <p className="text-[10px] font-sans uppercase tracking-[0.12em] text-[#73736D] dark:text-[#A3A098] truncate">
                        {analysis?.total_items || 0} pieces indexed
                      </p>
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={() =>
                      setMessages([
                        {
                          id: `welcome_${Date.now()}`,
                          sender: 'tailorbird',
                          text: "Fresh session started. Ask me anything about your wardrobe gaps, outfit pairings, or next smart purchase.",
                          suggested_followups: [
                            'What should I buy next?',
                            'Pairings for my existing bottoms',
                          ],
                        },
                      ])
                    }
                    className="px-2.5 py-1.5 rounded-[2px] border border-[#DEDDD7] dark:border-[#302E29] text-[10px] font-sans uppercase tracking-[0.12em] text-[#73736D] dark:text-[#A3A098] hover:text-[#222321] dark:hover:text-[#F2EFE9] hover:border-[#713D46] cursor-pointer shrink-0"
                  >
                    New Chat
                  </button>
                </div>

                {/* Quick Prompt Strip */}
                <div className="px-4 py-2.5 border-b border-[#DEDDD7] dark:border-[#302E29] flex items-center gap-2 overflow-x-auto hide-scrollbar bg-[#EDEBE6]/50 dark:bg-[#171614]/40">
                  {[
                    'What should I buy next?',
                    'Hybrid work capsule',
                    'Pair my bottoms',
                    'Balance my colors',
                  ].map((prompt, pIdx) => (
                    <button
                      key={pIdx}
                      type="button"
                      onClick={() => handleAsk(prompt)}
                      disabled={asking}
                      className="shrink-0 px-3 py-1 rounded-full bg-white dark:bg-[#201E1B] hover:border-[#713D46] text-[#222321] dark:text-[#F2EFE9] border border-[#DEDDD7] dark:border-[#302E29] text-xs font-sans transition-colors cursor-pointer"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>

                {/* Scrollable Message Thread */}
                <div className="flex-1 overflow-y-auto px-4 sm:px-5 py-4 space-y-4">
                  {messages.map((msg) => {
                    const isUser = msg.sender === 'user';
                    return (
                      <div
                        key={msg.id}
                        className={cn('flex flex-col', isUser ? 'items-end' : 'items-start')}
                      >
                        <div
                          className={cn(
                            'max-w-[88%] sm:max-w-[78%] rounded-2xl px-4 py-3 text-xs sm:text-sm leading-relaxed font-sans',
                            isUser
                              ? 'bg-[#222321] dark:bg-[#713D46] text-white rounded-br-xs shadow-xs'
                              : 'bg-[#EDEBE6] dark:bg-[#201E1B] text-[#222321] dark:text-[#F2EFE9] border border-[#DEDDD7] dark:border-[#302E29] rounded-bl-xs'
                          )}
                        >
                          {msg.structured_reply ? (
                            <div className="space-y-2.5">
                              <p>{msg.structured_reply.summary}</p>
                              {msg.structured_reply.recommendations.length > 0 && (
                                <div className="space-y-1">
                                  <span className="text-[10px] font-sans uppercase tracking-[0.12em] text-[#713D46] dark:text-[#B3747D] block">
                                    Recommendations
                                  </span>
                                  <ul className="list-disc list-inside space-y-1">
                                    {msg.structured_reply.recommendations.map((rec, rIdx) => (
                                      <li key={rIdx}>{rec}</li>
                                    ))}
                                  </ul>
                                </div>
                              )}
                              {msg.structured_reply.wardrobe_pairings.length > 0 && (
                                <div className="space-y-1">
                                  <span className="text-[10px] font-sans uppercase tracking-[0.12em] text-[#713D46] dark:text-[#B3747D] block">
                                    Pairings
                                  </span>
                                  <ul className="list-disc list-inside space-y-1">
                                    {msg.structured_reply.wardrobe_pairings.map((pair, pIdx) => (
                                      <li key={pIdx}>{pair}</li>
                                    ))}
                                  </ul>
                                </div>
                              )}
                            </div>
                          ) : (
                            <p className="whitespace-pre-wrap">{msg.text}</p>
                          )}

                          {msg.suggested_pairings && msg.suggested_pairings.length > 0 && (
                            <div className="mt-2.5 pt-2 border-t border-[#DEDDD7]/60 dark:border-[#302E29]/60 flex flex-wrap gap-1.5">
                              {msg.suggested_pairings.map((pair, pIdx) => (
                                <span
                                  key={pIdx}
                                  className="text-[10px] px-2 py-0.5 rounded-full bg-white dark:bg-[#171614] border border-[#DEDDD7] dark:border-[#302E29]"
                                >
                                  {pair}
                                </span>
                              ))}
                            </div>
                          )}

                          {msg.suggested_followups && msg.suggested_followups.length > 0 && (
                            <div className="mt-2.5 pt-2 border-t border-[#DEDDD7]/50 dark:border-[#302E29]/50 flex flex-wrap gap-1.5">
                              {msg.suggested_followups.map((followup, fIdx) => (
                                <button
                                  key={fIdx}
                                  type="button"
                                  onClick={() => handleAsk(followup)}
                                  disabled={asking}
                                  className="text-[11px] font-medium px-2.5 py-1 rounded-full bg-white dark:bg-[#171614] text-[#713D46] dark:text-[#B3747D] border border-[#713D46]/30 hover:bg-[#713D46]/10 cursor-pointer"
                                >
                                  {followup}
                                </button>
                              ))}
                            </div>
                          )}
                        </div>
                      </div>
                    );
                  })}

                  {asking && (
                    <div className="flex items-start">
                      <div className="px-4 py-3 rounded-2xl rounded-bl-xs bg-[#EDEBE6] dark:bg-[#201E1B] border border-[#DEDDD7] dark:border-[#302E29] flex items-center gap-2.5">
                        <AtelierSpinner size="xs" />
                        <span className="text-xs font-sans text-[#73736D] dark:text-[#A3A098]">
                          Thinking...
                        </span>
                      </div>
                    </div>
                  )}
                  <div ref={chatEndRef} />
                </div>

                {/* Sticky Bottom Composer */}
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    handleAsk();
                  }}
                  className="p-3 sm:p-4 border-t border-[#DEDDD7] dark:border-[#302E29] bg-[#EDEBE6]/70 dark:bg-[#201E1B]/70 flex items-center gap-2"
                >
                  <input
                    type="text"
                    value={queryInput}
                    onChange={(e) => setQueryInput(e.target.value)}
                    placeholder="Ask your stylist anything..."
                    disabled={asking}
                    className="flex-1 px-4 py-2.5 rounded-full bg-white dark:bg-[#171614] text-xs sm:text-sm text-[#222321] dark:text-[#F2EFE9] border border-[#DEDDD7] dark:border-[#302E29] focus:outline-none focus:border-[#713D46]"
                  />
                  <Button
                    type="submit"
                    disabled={asking || !queryInput.trim()}
                    className="rounded-full h-10 px-4 cursor-pointer shrink-0"
                    aria-label="Send message"
                  >
                    <Send className="w-4 h-4" />
                  </Button>
                </form>
              </div>
            )}

            {/* ------------------------------------------------------------- */}
            {/* TAB 3: SHOPPING DISCOVERY */}
            {/* ------------------------------------------------------------- */}
            {activeTab === 'shopping' && (
              <div className="space-y-6">
                <div>
                  <h2 className="text-xl font-serif text-[#222321] dark:text-[#F2EFE9]">
                    Shopping Discovery
                  </h2>
                  <p className="text-xs text-[#73736D] dark:text-[#A3A098] mt-0.5">
                    Live product recommendations require verified external shopping provider integration.
                  </p>
                </div>

                {/* Honest Provider Status */}
                {providerStatus && (
                  <div className="p-4 rounded-[3px] bg-white dark:bg-[#201E1B] border border-[#DEDDD7] dark:border-[#302E29] flex items-center justify-between text-xs">
                    <div className="flex items-center gap-2.5">
                      <Info className="w-4 h-4 text-[#713D46] shrink-0" />
                      <div>
                        <span className="font-serif font-medium text-[#222321] dark:text-[#F2EFE9]">
                          {providerStatus.provider_name}:{' '}
                        </span>
                        <span className="text-[#73736D] dark:text-[#A3A098]">{providerStatus.message}</span>
                      </div>
                    </div>
                    {providerStatus.is_live_configured ? (
                      <span className="text-[9px] font-sans font-semibold uppercase tracking-[0.14em] px-2 py-0.5 rounded-[2px] bg-emerald-100 dark:bg-emerald-950/40 text-emerald-800 dark:text-emerald-300 border border-emerald-300 dark:border-emerald-800/50">
                        Live API
                      </span>
                    ) : (
                      <span className="text-[9px] font-sans font-semibold uppercase tracking-[0.14em] px-2.5 py-0.5 rounded-[2px] bg-[#EDEBE6] dark:bg-[#24221F] text-[#222321] dark:text-[#F2EFE9] border border-[#DEDDD7] dark:border-[#302E29]">
                        Unconfigured
                      </span>
                    )}
                  </div>
                )}

                {shoppingRecs.length === 0 ? (
                  <div className="p-10 text-center bg-white dark:bg-[#201E1B] rounded-[3px] border border-[#DEDDD7] dark:border-[#302E29] space-y-4">
                    <div className="w-12 h-12 rounded-[2px] bg-[#EDEBE6] dark:bg-[#24221F] text-[#713D46] border border-[#DEDDD7] dark:border-[#302E29] flex items-center justify-center mx-auto">
                      <ShoppingBag className="w-5 h-5" />
                    </div>
                    <div className="max-w-md mx-auto space-y-1.5">
                      <h3 className="text-base font-serif text-[#222321] dark:text-[#F2EFE9]">
                        Live Shopping Catalog Unavailable
                      </h3>
                      <p className="text-xs text-[#73736D] dark:text-[#A3A098] leading-relaxed">
                        TailorBird never fabricates synthetic products, dummy prices, or fake affiliate links. Live shopping matches will appear here once a partner catalog is enabled.
                      </p>
                      <p className="text-xs text-[#713D46] dark:text-[#B3747D] pt-2 font-sans uppercase tracking-[0.1em]">
                        Your missing wardrobe essentials and pairing guides are accurately detailed in the Identified Gaps tab.
                      </p>
                    </div>
                    <div className="flex items-center justify-center gap-3">
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => setActiveTab('gaps')}
                        className="cursor-pointer rounded-[2px] font-sans text-[10px] uppercase tracking-[0.14em]"
                      >
                        View Identified Gaps
                      </Button>
                      <Button
                        size="sm"
                        onClick={() => setActiveTab('assistant')}
                        className="cursor-pointer rounded-[2px] font-sans text-[10px] uppercase tracking-[0.14em]"
                      >
                        Consult Stylist Assistant
                      </Button>
                    </div>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
                    {shoppingRecs.map((prod) => (
                      <div
                        key={prod.id}
                        className="bg-white dark:bg-[#201E1B] rounded-[3px] overflow-hidden border border-[#DEDDD7] dark:border-[#302E29] flex flex-col justify-between group transition-colors hover:border-[#713D46]"
                      >
                        <div>
                          {/* Image */}
                          <div className="aspect-square relative overflow-hidden bg-[#EDEBE6] dark:bg-[#201E1B]">
                            <img
                              src={prod.image_url}
                              alt={prod.title}
                              className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500"
                            />
                            <span className="absolute top-2.5 left-2.5 text-[9px] font-sans uppercase tracking-[0.14em] px-2 py-0.5 rounded-[2px] bg-[#222321]/85 text-[#F2EFE9] backdrop-blur-xs">
                              {prod.brand}
                            </span>
                          </div>

                          {/* Details */}
                          <div className="p-4 space-y-2">
                            <h4 className="text-xs font-serif text-[#222321] dark:text-[#F2EFE9] line-clamp-2">
                              {prod.title}
                            </h4>

                            <div className="flex items-center justify-between text-xs">
                              <span className="font-sans font-semibold text-[#222321] dark:text-[#F2EFE9]">
                                {prod.currency === 'INR' ? '₹' : '$'}
                                {prod.price.toLocaleString()}
                              </span>
                              {prod.rating && (
                                <span className="flex items-center gap-1 text-[11px] text-[#626B54] font-sans">
                                  <Star className="w-3 h-3 fill-[#626B54]" />
                                  {prod.rating}
                                </span>
                              )}
                            </div>

                            <p className="text-[11px] text-[#73736D] dark:text-[#A3A098] line-clamp-3 bg-[#EDEBE6] dark:bg-[#201E1B] p-2.5 rounded-[2px] border border-[#DEDDD7] dark:border-[#302E29]">
                              <strong className="text-[#222321] dark:text-[#F2EFE9] font-serif">Why: </strong>
                              {prod.match_reason}
                            </p>
                          </div>
                        </div>

                        {/* Action buttons */}
                        <div className="p-3 border-t border-[#DEDDD7] dark:border-[#302E29] space-y-2">
                          <a
                            href={prod.product_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="w-full py-2 px-3 rounded-[2px] bg-[#222321] text-[#F2EFE9] dark:bg-[#F2EFE9] dark:text-[#222321] text-[10px] font-sans uppercase tracking-[0.14em] flex items-center justify-center gap-1.5 hover:opacity-90 transition-opacity cursor-pointer"
                          >
                            <span>View Product</span>
                            <ExternalLink className="w-3 h-3" />
                          </a>

                          <div className="flex items-center gap-1.5">
                            <button
                              onClick={() => handleSaveProduct(prod)}
                              className={`flex-1 py-1.5 rounded-[2px] border text-[10px] font-sans uppercase tracking-[0.12em] flex items-center justify-center gap-1 transition-colors cursor-pointer ${
                                prod.is_saved
                                  ? 'bg-[#713D46]/15 text-[#713D46] border-[#713D46]/40'
                                  : 'border-[#DEDDD7] dark:border-[#302E29] text-[#222321] dark:text-[#F2EFE9] hover:border-[#713D46]'
                              }`}
                            >
                              <Bookmark className="w-3 h-3" />
                              <span>{prod.is_saved ? 'Saved' : 'Save'}</span>
                            </button>

                            <button
                              onClick={() => handleAlreadyOwn(prod)}
                              title="I already own a similar piece"
                              className="p-1.5 rounded-[2px] border border-[#DEDDD7] dark:border-[#302E29] text-[#73736D] hover:text-[#222321] dark:hover:text-[#F2EFE9] transition-colors cursor-pointer"
                            >
                              <Check className="w-3.5 h-3.5" />
                            </button>

                            <button
                              onClick={() => handleDismissProduct(prod)}
                              title="Not interested"
                              className="p-1.5 rounded-[2px] border border-[#DEDDD7] dark:border-[#302E29] text-[#73736D] hover:text-[#713D46] transition-colors cursor-pointer"
                            >
                              <EyeOff className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </>
        )}
      </div>
    </AppShell>
  );
};
