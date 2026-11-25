import React from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Sparkles,
  Umbrella,
  Sun,
  Layers,
  ShoppingBag,
  AlertCircle,
  CheckCircle2,
  ExternalLink,
  Watch,
  Info,
  ArrowRight,
  CloudOff,
} from 'lucide-react';
import { Recommendation } from '../../types';
import { resolveImageUrl, FALLBACK_POST_IMAGE } from '../../utils/imageUrl';

interface DailySuggestionsSectionsProps {
  recommendation: Recommendation;
  compact?: boolean;
}

export const DailySuggestionsSections: React.FC<DailySuggestionsSectionsProps> = ({
  recommendation,
  compact = false,
}) => {
  const navigate = useNavigate();

  const complements = recommendation.complements || [];
  const weatherSuggestions = recommendation.weatherSuggestions || [];
  const wardrobeGaps = recommendation.wardrobeGaps || [];
  const discoverProducts = recommendation.discoverProducts || [];
  const productStatus = recommendation.productDiscoveryStatus;
  const weatherStatus = recommendation.weatherStatus;
  const mlActive = recommendation.reasoning?.ml_active;

  const hasAnySection =
    complements.length > 0 ||
    weatherSuggestions.length > 0 ||
    wardrobeGaps.length > 0 ||
    discoverProducts.length > 0 ||
    weatherStatus?.available === false ||
    productStatus !== null;

  if (!hasAnySection) return null;

  return (
    <div className="space-y-5 pt-4">
      {/* Model Fallback Transparency Indicator (when ML model unavailable) */}
      {mlActive === false && recommendation.status !== 'no_items' && (
        <div className="px-4 py-2.5 rounded-[3px] bg-[#F8F6F1] dark:bg-[#1E1B18] border border-[#EAE3D8] dark:border-[#36322D] flex items-center gap-2 text-[11px] text-[#75624D] dark:text-[#C2AB95]">
          <Info className="w-3.5 h-3.5 shrink-0" />
          <span>
            Curated via deterministic wardrobe compatibility rules (ML ranker fallback active).
          </span>
        </div>
      )}

      {/* 1. COMPLETE THE LOOK (Complementary Accessories & Personal Care) */}
      {complements.length > 0 && (
        <section className="rounded-[4px] bg-[#FFFFFF] dark:bg-[#211E1B] border border-[#EAE3D8] dark:border-[#36322D] p-5 sm:p-6 space-y-4">
          <div className="flex items-center justify-between border-b border-[#EAE3D8] dark:border-[#36322D] pb-3">
            <div>
              <span className="text-[10px] font-sans font-bold uppercase tracking-[0.2em] text-[#75624D] dark:text-[#C2AB95] block">
                COMPLETE THE LOOK
              </span>
              <h3 className="text-lg sm:text-xl font-serif text-[#25231F] dark:text-[#F8F6F1] mt-0.5">
                Complementary Accessories &amp; Finishing Touches
              </h3>
            </div>
            <Watch className="w-4 h-4 text-[#A68B72]" />
          </div>

          <div className={`grid gap-3 ${compact ? 'grid-cols-1 sm:grid-cols-2' : 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-4'}`}>
            {complements.map((comp) => {
              const imgUrl = comp.image_url ? resolveImageUrl(comp.image_url) : null;
              return (
                <div
                  key={comp.id}
                  onClick={() => comp.is_owned && comp.clothing_id && navigate(`/wardrobe/${comp.clothing_id}`)}
                  className={`rounded-[3px] border p-3.5 flex flex-col justify-between gap-3 transition-colors ${
                    comp.is_owned
                      ? 'bg-[#F8F6F1] dark:bg-[#1A1815] border-[#EAE3D8] dark:border-[#36322D] hover:border-[#526052] cursor-pointer'
                      : 'bg-[#FFFFFF] dark:bg-[#25221F] border-dashed border-[#EAE3D8] dark:border-[#36322D]'
                  }`}
                >
                  <div className="flex items-start gap-3">
                    {imgUrl ? (
                      <img
                        src={imgUrl}
                        alt={comp.name}
                        onError={(e) => {
                          e.currentTarget.style.display = 'none';
                        }}
                        className="w-12 h-12 rounded-[2px] object-cover border border-[#EAE3D8] dark:border-[#36322D] shrink-0 bg-[#EAE3D8]"
                      />
                    ) : (
                      <div className="w-12 h-12 rounded-[2px] bg-[#F8F6F1] dark:bg-[#1A1815] border border-[#EAE3D8] dark:border-[#36322D] flex items-center justify-center shrink-0 text-[#75624D]">
                        <Sparkles className="w-4 h-4" />
                      </div>
                    )}

                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <span
                          className={`text-[9px] font-mono uppercase tracking-[0.12em] px-1.5 py-0.5 rounded-[2px] ${
                            comp.is_owned
                              ? 'bg-[#526052]/15 text-[#526052] dark:text-[#9CB39C]'
                              : 'bg-[#75624D]/12 text-[#75624D] dark:text-[#C2AB95]'
                          }`}
                        >
                          {comp.is_owned
                            ? 'In Your Wardrobe'
                            : comp.suggestion_type === 'contextual_product'
                            ? 'Styling Note'
                            : 'Not in Wardrobe'}
                        </span>
                      </div>
                      <h4 className="text-xs font-serif font-medium text-[#25231F] dark:text-[#F8F6F1] truncate">
                        {comp.name}
                      </h4>
                      <p className="text-[11px] text-[#A68B72] dark:text-[#B8A99A] leading-snug">
                        {comp.reason}
                      </p>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* 2. WEATHER ESSENTIALS (Only when real weather is available, or honest unavailable notice) */}
      {(weatherSuggestions.length > 0 || weatherStatus?.available === false) && (
        <section className="rounded-[4px] bg-[#FFFFFF] dark:bg-[#211E1B] border border-[#EAE3D8] dark:border-[#36322D] p-5 sm:p-6 space-y-4">
          <div className="flex items-center justify-between border-b border-[#EAE3D8] dark:border-[#36322D] pb-3">
            <div>
              <span className="text-[10px] font-sans font-bold uppercase tracking-[0.2em] text-[#75624D] dark:text-[#C2AB95] block">
                WEATHER ESSENTIALS
              </span>
              <h3 className="text-lg sm:text-xl font-serif text-[#25231F] dark:text-[#F8F6F1] mt-0.5">
                Climate &amp; Protection Guidance
              </h3>
            </div>
            {weatherStatus?.available === false ? (
              <CloudOff className="w-4 h-4 text-[#A68B72]" />
            ) : (
              <Sun className="w-4 h-4 text-[#75624D]" />
            )}
          </div>

          {weatherStatus?.available === false ? (
            <div className="p-3.5 rounded-[3px] bg-[#F8F6F1] dark:bg-[#1A1815] border border-[#EAE3D8] dark:border-[#36322D] text-xs text-[#A68B72] dark:text-[#B8A99A]">
              {weatherStatus.message || 'Live weather service is currently unavailable. Outfit recommendations were curated without weather additions.'}
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {weatherSuggestions.map((ws) => {
                const imgUrl = ws.image_url ? resolveImageUrl(ws.image_url) : null;
                return (
                  <div
                    key={ws.id}
                    onClick={() => ws.is_owned && ws.clothing_id && navigate(`/wardrobe/${ws.clothing_id}`)}
                    className={`rounded-[3px] border p-3.5 flex items-start gap-3 ${
                      ws.is_owned
                        ? 'bg-[#F8F6F1] dark:bg-[#1A1815] border-[#EAE3D8] dark:border-[#36322D] cursor-pointer hover:border-[#526052]'
                        : 'bg-[#FFFFFF] dark:bg-[#25221F] border-[#EAE3D8] dark:border-[#36322D]'
                    }`}
                  >
                    {imgUrl ? (
                      <img
                        src={imgUrl}
                        alt={ws.title}
                        onError={(e) => {
                          e.currentTarget.src = FALLBACK_POST_IMAGE;
                        }}
                        className="w-11 h-11 rounded-[2px] object-cover border border-[#EAE3D8] shrink-0"
                      />
                    ) : (
                      <div className="w-11 h-11 rounded-[2px] bg-[#F8F6F1] dark:bg-[#1A1815] border border-[#EAE3D8] dark:border-[#36322D] flex items-center justify-center shrink-0 text-[#75624D]">
                        <Umbrella className="w-4 h-4" />
                      </div>
                    )}
                    <div className="space-y-1 flex-1 min-w-0">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-serif font-medium text-[#25231F] dark:text-[#F8F6F1]">
                          {ws.title}
                        </span>
                        <span
                          className={`text-[9px] font-mono uppercase tracking-[0.1em] px-1.5 py-0.5 rounded-[2px] ${
                            ws.is_owned
                              ? 'bg-[#526052]/15 text-[#526052] dark:text-[#9CB39C]'
                              : 'bg-[#75624D]/12 text-[#75624D] dark:text-[#C2AB95]'
                          }`}
                        >
                          {ws.is_owned ? 'Owned' : 'Missing'}
                        </span>
                      </div>
                      <p className="text-[11px] text-[#A68B72] dark:text-[#B8A99A] leading-snug">
                        {ws.message}
                      </p>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      )}

      {/* 3. WARDROBE GAPS & 4. DISCOVER PRODUCTS */}
      {(wardrobeGaps.length > 0 || productStatus !== null) && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {/* Wardrobe Gaps */}
          {wardrobeGaps.length > 0 && (
            <section className="rounded-[4px] bg-[#FFFFFF] dark:bg-[#211E1B] border border-[#EAE3D8] dark:border-[#36322D] p-5 space-y-3.5">
              <div className="flex items-center justify-between border-b border-[#EAE3D8] dark:border-[#36322D] pb-2.5">
                <div>
                  <span className="text-[10px] font-sans font-bold uppercase tracking-[0.2em] text-[#75624D] dark:text-[#C2AB95] block">
                    WARDROBE GAPS
                  </span>
                  <h3 className="text-base font-serif text-[#25231F] dark:text-[#F8F6F1]">
                    Improve Future Combinations
                  </h3>
                </div>
                <button
                  type="button"
                  onClick={() => navigate('/wardrobe-gap')}
                  className="text-[10px] font-mono uppercase tracking-[0.12em] text-[#75624D] dark:text-[#C2AB95] hover:underline flex items-center gap-1 cursor-pointer"
                >
                  <span>Full Studio</span>
                  <ArrowRight className="w-3 h-3" />
                </button>
              </div>

              <div className="space-y-2.5">
                {wardrobeGaps.map((g, idx) => (
                  <div
                    key={g.gap_id || idx}
                    className="p-3 rounded-[3px] bg-[#F8F6F1] dark:bg-[#1A1815] border border-[#EAE3D8] dark:border-[#36322D] space-y-1"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-serif font-medium text-[#25231F] dark:text-[#F8F6F1]">
                        {g.title}
                      </span>
                      <span className="text-[9px] font-mono uppercase tracking-[0.12em] text-[#75624D]">
                        {g.priority}
                      </span>
                    </div>
                    <p className="text-[11px] text-[#A68B72] dark:text-[#B8A99A] leading-snug">
                      {g.reason}
                    </p>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Discover Products (Strict Real Catalogue Only) */}
          <section className="rounded-[4px] bg-[#FFFFFF] dark:bg-[#211E1B] border border-[#EAE3D8] dark:border-[#36322D] p-5 space-y-3.5">
            <div className="flex items-center justify-between border-b border-[#EAE3D8] dark:border-[#36322D] pb-2.5">
              <div>
                <span className="text-[10px] font-sans font-bold uppercase tracking-[0.2em] text-[#75624D] dark:text-[#C2AB95] block">
                  DISCOVER PRODUCTS
                </span>
                <h3 className="text-base font-serif text-[#25231F] dark:text-[#F8F6F1]">
                  Verified Shopping Matches
                </h3>
              </div>
              <ShoppingBag className="w-4 h-4 text-[#A68B72]" />
            </div>

            {discoverProducts.length > 0 && productStatus?.is_live_configured ? (
              <div className="space-y-2.5">
                {discoverProducts.slice(0, 3).map((prod) => (
                  <a
                    key={prod.id}
                    href={prod.product_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="p-3 rounded-[3px] bg-[#F8F6F1] dark:bg-[#1A1815] border border-[#EAE3D8] dark:border-[#36322D] hover:border-[#75624D] flex items-center gap-3 transition-colors"
                  >
                    {prod.image_url && (
                      <img
                        src={prod.image_url}
                        alt={prod.title}
                        onError={(e) => {
                          e.currentTarget.style.display = 'none';
                        }}
                        className="w-11 h-11 rounded-[2px] object-cover border border-[#EAE3D8] shrink-0"
                      />
                    )}
                    <div className="flex-1 min-w-0">
                      <p className="text-xs font-serif text-[#25231F] dark:text-[#F8F6F1] truncate">
                        {prod.title}
                      </p>
                      <p className="text-[10px] font-mono text-[#75624D] dark:text-[#C2AB95]">
                        {prod.brand} · {prod.currency === 'INR' ? '₹' : '$'}
                        {prod.price.toLocaleString()}
                      </p>
                    </div>
                    <ExternalLink className="w-3.5 h-3.5 text-[#A68B72] shrink-0" />
                  </a>
                ))}
              </div>
            ) : (
              <div className="p-4 rounded-[3px] bg-[#F8F6F1] dark:bg-[#1A1815] border border-[#EAE3D8] dark:border-[#36322D] space-y-1.5 text-xs">
                <p className="font-serif font-medium text-[#25231F] dark:text-[#F8F6F1]">
                  Live Product Catalogue Unavailable
                </p>
                <p className="text-[11px] text-[#A68B72] dark:text-[#B8A99A] leading-relaxed">
                  {productStatus?.message ||
                    'External shopping provider is not configured. TailorBird never fabricates product listings, brands, or prices.'}
                </p>
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
};
