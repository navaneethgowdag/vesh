import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { ShoppingBag, Heart, Check, X, ExternalLink, Search } from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { EditorialPageHeader } from '../components/editorial/EditorialPageHeader';
import { Button } from '../components/ui/Button';
import { PullToRefresh } from '../components/ui/PullToRefresh';
import { useApp } from '../context/AppContext';
import { api } from '../services/api';
import { getGarmentCategoryLabel } from '../utils/garmentName';
import { FALLBACK_POST_IMAGE } from '../utils/imageUrl';

interface ShoppingProduct {
  id: string;
  title: string;
  brand?: string;
  price: number;
  currency?: string;
  category: string;
  image_url?: string;
  product_url?: string;
  match_reason?: string;
  is_saved?: boolean;
}

export const ShoppingDiscovery: React.FC = () => {
  const { showToast } = useApp();
  const navigate = useNavigate();

  const [products, setProducts] = useState<ShoppingProduct[]>([]);
  const [providerStatus, setProviderStatus] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('All');

  const loadShopping = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const data = await api.wardrobeGap.getShoppingRecommendations(12);
      setProducts(Array.isArray(data?.recommendations) ? data.recommendations : []);
      setProviderStatus(data?.provider_status || null);
    } catch {
      showToast('Could not load shopping recommendations.', 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    loadShopping();
  }, [loadShopping]);

  const categories = useMemo(() => {
    const cats = new Set<string>(['All']);
    products.forEach((p) => {
      cats.add(getGarmentCategoryLabel(p.category));
    });
    return Array.from(cats);
  }, [products]);

  const filteredProducts = useMemo(() => {
    return products.filter((p) => {
      const catLabel = getGarmentCategoryLabel(p.category);
      if (selectedCategory !== 'All' && catLabel !== selectedCategory) return false;
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        return (
          (p.title || '').toLowerCase().includes(q) ||
          (p.brand || '').toLowerCase().includes(q) ||
          catLabel.toLowerCase().includes(q) ||
          (p.match_reason || '').toLowerCase().includes(q)
        );
      }
      return true;
    });
  }, [products, selectedCategory, searchQuery]);

  const handleSave = async (prod: ShoppingProduct) => {
    try {
      await api.wardrobeGap.saveProduct(prod.id);
      setProducts((prev) => prev.map((p) => (p.id === prod.id ? { ...p, is_saved: true } : p)));
      showToast('Saved to wishlist.', 'success');
    } catch {
      showToast('Could not save item.', 'info');
    }
  };

  const handleAlreadyOwn = async (prod: ShoppingProduct) => {
    try {
      await api.wardrobeGap.markAlreadyOwned(prod.id, prod.category);
      setProducts((prev) => prev.filter((p) => p.id !== prod.id));
      showToast('Noted as already owned.', 'success');
    } catch {
      showToast('Could not update preference.', 'info');
    }
  };

  const handleDismiss = async (prod: ShoppingProduct) => {
    try {
      await api.wardrobeGap.dismissProduct(prod.id);
      setProducts((prev) => prev.filter((p) => p.id !== prod.id));
      showToast('Item dismissed.', 'info');
    } catch {
      showToast('Could not dismiss item.', 'info');
    }
  };

  return (
    <AppShell>
      <PullToRefresh onRefresh={() => loadShopping(true)}>
        <div className="space-y-6 pb-20">
          <EditorialPageHeader
            title="Shopping"
            italicTitle="Discovery"
            description="Pieces selected to complement what you already own."
            actions={
              <Button variant="outline" size="sm" onClick={() => navigate('/insights?tab=gaps')}>
                View Wardrobe Gaps
              </Button>
            }
          />

          {/* Search & Category Filter */}
          {products.length > 0 && (
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="relative flex-1 max-w-md">
                <Search className="w-4 h-4 text-[#656A63] absolute left-3.5 top-3.5" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search by piece, brand, or fit..."
                  className="w-full pl-10 pr-4 py-2.5 min-h-[42px] rounded-[3px] bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] text-sm text-[#232923] dark:text-[#F5F1E8] focus:outline-none focus:border-[#23483E]"
                />
              </div>
              <div className="flex items-center gap-1.5 overflow-x-auto pb-1 hide-scrollbar">
                {categories.map((cat) => (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => setSelectedCategory(cat)}
                    className={`px-3 py-1.5 min-h-[36px] rounded-[3px] text-xs font-medium whitespace-nowrap transition-colors cursor-pointer ${
                      selectedCategory === cat
                        ? 'bg-[#23483E] text-[#F5F1E8]'
                        : 'bg-[#EFEAE0] dark:bg-[#1F2421] text-[#656A63] dark:text-[#A3ABA5] hover:text-[#232923]'
                    }`}
                  >
                    {cat}
                  </button>
                ))}
              </div>
            </div>
          )}

          {loading ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
              {[1, 2, 3, 4].map((n) => (
                <div
                  key={n}
                  className="rounded-[4px] bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] overflow-hidden animate-pulse"
                >
                  <div className="aspect-[3/4] bg-[#EFEAE0] dark:bg-[#262C28]" />
                  <div className="p-4 space-y-2">
                    <div className="h-4 w-28 bg-[#EFEAE0] dark:bg-[#262C28] rounded-[2px]" />
                    <div className="h-3 w-full bg-[#EFEAE0] dark:bg-[#262C28] rounded-[2px]" />
                  </div>
                </div>
              ))}
            </div>
          ) : filteredProducts.length === 0 ? (
            <div className="p-10 text-center bg-white dark:bg-[#1F2421] rounded-[4px] border border-[#DDD8CC] dark:border-[#343B36] space-y-4">
              <ShoppingBag className="w-8 h-8 text-[#23483E] dark:text-[#79A896] mx-auto" />
              <div className="max-w-md mx-auto space-y-1.5">
                <h2 className="text-lg font-sans font-semibold text-[#232923] dark:text-[#F5F1E8]">
                  {products.length === 0
                    ? 'No live product matches available'
                    : 'No matching items found'}
                </h2>
                <p className="text-sm text-[#656A63] dark:text-[#A3ABA5]">
                  {providerStatus?.message ||
                    'Missing wardrobe essentials are detailed in Wardrobe Insights.'}
                </p>
              </div>
              <div className="flex items-center justify-center gap-3">
                <Button variant="outline" size="sm" onClick={() => navigate('/insights?tab=gaps')}>
                  View Wardrobe Gaps
                </Button>
                <Button variant="primary" size="sm" onClick={() => navigate('/ask-stylist')}>
                  Ask Stylist
                </Button>
              </div>
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
              {filteredProducts.map((prod, idx) => {
                const catLabel = getGarmentCategoryLabel(prod.category);
                const surfaceClass =
                  idx % 3 === 0
                    ? 'bg-[#E3B29D]/25 dark:bg-[#262C28]'
                    : idx % 3 === 1
                      ? 'bg-[#A3B8CE]/25 dark:bg-[#262C28]'
                      : 'bg-[#EBD386]/25 dark:bg-[#262C28]';
                return (
                  <article
                    key={prod.id}
                    className="group bg-white dark:bg-[#1F2421] rounded-[4px] border border-[#DDD8CC] dark:border-[#343B36] overflow-hidden flex flex-col justify-between transition-colors hover:border-[#23483E]"
                  >
                    <div>
                      <div className={`aspect-[3/4] relative overflow-hidden ${surfaceClass}`}>
                        <img
                          src={prod.image_url || FALLBACK_POST_IMAGE}
                          alt={catLabel}
                          loading="lazy"
                          decoding="async"
                          onError={(e) => {
                            if (e.currentTarget.src !== FALLBACK_POST_IMAGE) {
                              e.currentTarget.src = FALLBACK_POST_IMAGE;
                            }
                          }}
                          className="w-full h-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                        />
                        <span className="absolute top-2.5 left-2.5 px-2.5 py-0.5 rounded-[2px] bg-[#EBD386]/95 dark:bg-[#171A18]/90 text-[#232923] dark:text-[#F5F1E8] text-xs font-medium">
                          {catLabel}
                        </span>
                      </div>

                      <div className="p-4 space-y-2.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-medium text-[#656A63] dark:text-[#A3ABA5] truncate">
                            {prod.brand || 'Curated Match'}
                          </span>
                          <span className="text-sm font-semibold text-[#232923] dark:text-[#F5F1E8] shrink-0">
                            {prod.currency === 'INR' ? '₹' : '$'}
                            {prod.price.toLocaleString()}
                          </span>
                        </div>

                        {prod.match_reason && (
                          <p className="text-xs text-[#656A63] dark:text-[#A3ABA5] bg-[#EFEAE0]/70 dark:bg-[#262C28] p-2.5 rounded-[3px] line-clamp-3">
                            {prod.match_reason}
                          </p>
                        )}
                      </div>
                    </div>

                    <div className="px-4 pb-4 pt-2 flex items-center gap-2">
                      {prod.product_url && (
                        <a
                          href={prod.product_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="flex-1 inline-flex items-center justify-center gap-1.5 min-h-[38px] px-3 rounded-[3px] bg-[#23483E] hover:bg-[#1A362E] text-[#F5F1E8] text-xs font-medium transition-colors"
                        >
                          <span>View</span>
                          <ExternalLink className="w-3.5 h-3.5" />
                        </a>
                      )}
                      <button
                        type="button"
                        onClick={() => handleSave(prod)}
                        disabled={Boolean(prod.is_saved)}
                        title="Save to wishlist"
                        aria-label="Save to wishlist"
                        className="min-h-[38px] min-w-[38px] flex items-center justify-center rounded-[3px] border border-[#DDD8CC] dark:border-[#343B36] hover:border-[#23483E] text-[#232923] dark:text-[#F5F1E8] cursor-pointer"
                      >
                        <Heart className={`w-4 h-4 ${prod.is_saved ? 'fill-[#C96C4B] text-[#C96C4B]' : ''}`} />
                      </button>
                      <button
                        type="button"
                        onClick={() => handleAlreadyOwn(prod)}
                        title="Already own"
                        aria-label="Already own"
                        className="min-h-[38px] min-w-[38px] flex items-center justify-center rounded-[3px] border border-[#DDD8CC] dark:border-[#343B36] hover:border-[#23483E] text-[#656A63] hover:text-[#23483E] cursor-pointer"
                      >
                        <Check className="w-4 h-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDismiss(prod)}
                        title="Dismiss"
                        aria-label="Dismiss"
                        className="min-h-[38px] min-w-[38px] flex items-center justify-center rounded-[3px] border border-[#DDD8CC] dark:border-[#343B36] hover:border-[#B44D4D] text-[#656A63] hover:text-[#B44D4D] cursor-pointer"
                      >
                        <X className="w-4 h-4" />
                      </button>
                    </div>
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
