import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Recommendation } from '../../types';
import { resolveImageUrl } from '../../utils/imageUrl';

interface DailySuggestionsSectionsProps {
  recommendation: Recommendation;
  compact?: boolean;
}

const SVG_BASE = {
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.5,
  strokeLinecap: 'round' as const,
  strokeLinejoin: 'round' as const,
};

function AtelierWatchIcon({ className = 'w-4 h-4' }: { className?: string }) {
  return (
    <svg {...SVG_BASE} className={className} aria-hidden="true">
      <path d="M9.5 2h5l.6 3.1a6.5 6.5 0 0 0-6.2 0L9.5 2Z" />
      <path d="M9.5 22h5l.6-3.1a6.5 6.5 0 0 1-6.2 0L9.5 22Z" />
      <circle cx="12" cy="12" r="5.5" />
      <path d="M12 9v3.2l2.1 1.3" />
      <path d="M17.5 11v2" />
    </svg>
  );
}

function AtelierChainIcon({ className = 'w-4 h-4' }: { className?: string }) {
  return (
    <svg {...SVG_BASE} className={className} aria-hidden="true">
      <path d="M6.5 4.5C6.5 9.2 9 13 12 13s5.5-3.8 5.5-8.5" strokeDasharray="1.8 1.8" />
      <path d="M12 13v2.5" />
      <polygon points="12,15.5 14.5,18.5 12,21.5 9.5,18.5" />
    </svg>
  );
}

function AtelierBagIcon({ className = 'w-4 h-4' }: { className?: string }) {
  return (
    <svg {...SVG_BASE} className={className} aria-hidden="true">
      <path d="M8.5 8V6.2a3.5 3.5 0 0 1 7 0V8" />
      <rect x="4.5" y="8" width="15" height="12" rx="2" />
      <path d="M4.5 12.2h15" />
      <path d="M10.5 12.2v1.8h3v-1.8" />
    </svg>
  );
}

function AtelierBeltIcon({ className = 'w-4 h-4' }: { className?: string }) {
  return (
    <svg {...SVG_BASE} className={className} aria-hidden="true">
      <rect x="2.5" y="9" width="19" height="6" rx="1.5" />
      <rect x="8.5" y="7.5" width="7" height="9" rx="1" />
      <path d="M12 12h3.5" />
    </svg>
  );
}

function AtelierSunglassesIcon({ className = 'w-4 h-4' }: { className?: string }) {
  return (
    <svg {...SVG_BASE} className={className} aria-hidden="true">
      <path d="M3 10.5h18" />
      <path d="M3.5 10.5c0 3.6 1.5 5.5 4 5.5s3.5-1.8 3.5-4.5c0-.4-.2-1-.6-1" />
      <path d="M20.5 10.5c0 3.6-1.5 5.5-4 5.5s-3.5-1.8-3.5-4.5c0-.4.2-1 .6-1" />
      <path d="M10.8 11.8c.8-.5 1.6-.5 2.4 0" />
    </svg>
  );
}

function AtelierUmbrellaIcon({ className = 'w-4 h-4' }: { className?: string }) {
  return (
    <svg {...SVG_BASE} className={className} aria-hidden="true">
      <path d="M3.5 12.5a8.5 8.5 0 0 1 17 0Z" />
      <path d="M12 12.5v6.2a1.8 1.8 0 0 1-3.6 0" />
      <path d="M12 4v-1" />
      <path d="M12 4c-2.5 2.4-3.8 5.2-4 8.5" />
      <path d="M12 4c2.5 2.4 3.8 5.2 4 8.5" />
    </svg>
  );
}

function AtelierRaincoatIcon({ className = 'w-4 h-4' }: { className?: string }) {
  return (
    <svg {...SVG_BASE} className={className} aria-hidden="true">
      <path d="M9 5.5a3 3 0 0 1 6 0L18.5 8l1.5 5.5-2.5.8L16.5 10v10.5h-9V10l-1 4.3-2.5-.8L5.5 8 9 5.5Z" />
      <path d="M12 7v13.5" />
      <path d="M12 11.5h2" />
    </svg>
  );
}

function AtelierSweaterIcon({ className = 'w-4 h-4' }: { className?: string }) {
  return (
    <svg {...SVG_BASE} className={className} aria-hidden="true">
      <path d="M8.5 4.5c1.5 1.8 5.5 1.8 7 0L19 6.5l2 7.5-3 .8L17 9.8V20H7V9.8l-1 5-3-.8 2-7.5 3.5-2Z" />
      <path d="M7 17.5h10" />
    </svg>
  );
}

function AtelierCapIcon({ className = 'w-4 h-4' }: { className?: string }) {
  return (
    <svg {...SVG_BASE} className={className} aria-hidden="true">
      <path d="M4.5 14a7 7 0 0 1 14 0v1.5h-14V14Z" />
      <path d="M14.5 15.5h5.8c.5 0 .7.8.2 1.2-1.8 1.2-4.8 1.5-8 1.3" />
      <circle cx="11.5" cy="7" r=".7" fill="currentColor" stroke="none" />
    </svg>
  );
}

function AtelierLinenIcon({ className = 'w-4 h-4' }: { className?: string }) {
  return (
    <svg {...SVG_BASE} className={className} aria-hidden="true">
      <path d="M8.5 4.5 12 7l3.5-2.5L19 6.8l-1.6 3.7-1.4-.6V20H8V9.9l-1.4.6L5 6.8l3.5-2.3Z" />
      <path d="M4 13.5c1.5-.8 2.8-.8 4.2 0" />
      <path d="M15.8 16c1.4-.8 2.8-.8 4.2 0" />
    </svg>
  );
}

function AtelierScarfIcon({ className = 'w-4 h-4' }: { className?: string }) {
  return (
    <svg {...SVG_BASE} className={className} aria-hidden="true">
      <rect x="6" y="4.5" width="12" height="5.5" rx="2.5" />
      <path d="M9 10v9.5l3-1.5" />
      <path d="M15 10v8l-2-1" />
    </svg>
  );
}

function AtelierFlaconIcon({ className = 'w-4 h-4' }: { className?: string }) {
  return (
    <svg {...SVG_BASE} className={className} aria-hidden="true">
      <rect x="9.5" y="3.5" width="5" height="3" rx="0.8" />
      <path d="M10.5 6.5h3v2h-3z" />
      <rect x="6.5" y="8.5" width="11" height="11.5" rx="2" />
      <path d="M9.5 13h5" />
    </svg>
  );
}

function AtelierGapRulerIcon({ className = 'w-4 h-4' }: { className?: string }) {
  return (
    <svg {...SVG_BASE} className={className} aria-hidden="true">
      <path d="M4 20V5.5L18.5 20H4Z" />
      <path d="M7.5 16.5v-4.2l4.2 4.2H7.5Z" />
    </svg>
  );
}

function AtelierArrowRightIcon({ className = 'w-3 h-3' }: { className?: string }) {
  return (
    <svg {...SVG_BASE} className={className} aria-hidden="true">
      <path d="M5 12h14" />
      <path d="m13 6 6 6-6 6" />
    </svg>
  );
}

function AtelierCloudOffIcon({ className = 'w-4 h-4' }: { className?: string }) {
  return (
    <svg {...SVG_BASE} className={className} aria-hidden="true">
      <path d="M4.5 16.5A3.5 3.5 0 0 1 7.8 10a5.2 5.2 0 0 1 9.5-.8A3.3 3.3 0 0 1 18.2 16.5" />
      <path d="M4 4l16 16" />
    </svg>
  );
}

function renderAccessoryIcon(articleType?: string, name?: string) {
  const token = `${articleType || ''} ${name || ''}`.toLowerCase();
  if (token.includes('watch') || token.includes('chronograph') || token.includes('timepiece')) {
    return <AtelierWatchIcon className="w-5 h-5" />;
  }
  if (token.includes('chain') || token.includes('necklace') || token.includes('pendant') || token.includes('locket')) {
    return <AtelierChainIcon className="w-5 h-5" />;
  }
  if (
    token.includes('bag') ||
    token.includes('tote') ||
    token.includes('backpack') ||
    token.includes('satchel') ||
    token.includes('crossbody') ||
    token.includes('briefcase') ||
    token.includes('clutch') ||
    token.includes('sling') ||
    token.includes('purse')
  ) {
    return <AtelierBagIcon className="w-5 h-5" />;
  }
  if (token.includes('belt')) {
    return <AtelierBeltIcon className="w-5 h-5" />;
  }
  if (token.includes('sunglass') || token.includes('eyewear')) {
    return <AtelierSunglassesIcon className="w-5 h-5" />;
  }
  if (token.includes('scarf') || token.includes('stole') || token.includes('muffler')) {
    return <AtelierScarfIcon className="w-5 h-5" />;
  }
  return <AtelierFlaconIcon className="w-5 h-5" />;
}

function renderWeatherIcon(category?: string, title?: string) {
  const token = `${category || ''} ${title || ''}`.toLowerCase();
  if (token.includes('umbrella')) {
    return <AtelierUmbrellaIcon className="w-5 h-5" />;
  }
  if (token.includes('raincoat') || token.includes('rain jacket') || token.includes('trench') || token.includes('waterproof')) {
    return <AtelierRaincoatIcon className="w-5 h-5" />;
  }
  if (token.includes('sweater') || token.includes('knit') || token.includes('outerwear') || token.includes('coat') || token.includes('cardigan')) {
    return <AtelierSweaterIcon className="w-5 h-5" />;
  }
  if (token.includes('sunglass') || token.includes('uv')) {
    return <AtelierSunglassesIcon className="w-5 h-5" />;
  }
  if (token.includes('cap') || token.includes('hat') || token.includes('sun_protection')) {
    return <AtelierCapIcon className="w-5 h-5" />;
  }
  if (token.includes('breathable') || token.includes('linen') || token.includes('cotton') || token.includes('humid')) {
    return <AtelierLinenIcon className="w-5 h-5" />;
  }
  return <AtelierSweaterIcon className="w-5 h-5" />;
}

const SuggestionThumb: React.FC<{
  imageUrl: string | null;
  alt: string;
  sizeClass: string;
  fallback: React.ReactNode;
}> = ({ imageUrl, alt, sizeClass, fallback }) => {
  const [failed, setFailed] = useState(false);

  if (!imageUrl || failed) {
    return (
      <div
        className={`${sizeClass} rounded-[2px] bg-[#F5F1E8] dark:bg-[#1A1815] border border-[#EFEAE0] dark:border-[#343B36] flex items-center justify-center shrink-0 text-[#23483E] dark:text-[#C2AB95]`}
      >
        {fallback}
      </div>
    );
  }

  return (
    <img
      src={imageUrl}
      alt={alt}
      onError={() => setFailed(true)}
      className={`${sizeClass} rounded-[2px] object-cover border border-[#EFEAE0] dark:border-[#343B36] shrink-0 bg-[#EFEAE0]`}
    />
  );
};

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
  const showLiveProducts = discoverProducts.length > 0 && Boolean(productStatus?.is_live_configured);

  const hasAnySection =
    complements.length > 0 ||
    weatherSuggestions.length > 0 ||
    wardrobeGaps.length > 0 ||
    showLiveProducts ||
    weatherStatus?.available === false;

  if (!hasAnySection) return null;

  return (
    <div className="space-y-5 pt-4">
      {/* 1. WEATHER ESSENTIALS (Hardcoded wardrobe-aware climate essentials) */}
      {(weatherSuggestions.length > 0 || weatherStatus?.available === false) && (
        <section className="rounded-[4px] bg-[#FFFFFF] dark:bg-[#211E1B] border border-[#EFEAE0] dark:border-[#343B36] p-5 sm:p-6 space-y-4">
          <div className="flex items-center justify-between border-b border-[#EFEAE0] dark:border-[#343B36] pb-3">
            <div>
              <span className="text-[10px] font-sans font-bold uppercase tracking-[0.2em] text-[#23483E] dark:text-[#C2AB95] block">
                WEATHER ESSENTIALS
              </span>
              <h3 className="text-lg sm:text-xl font-serif text-[#232923] dark:text-[#F5F1E8] mt-0.5">
                Weather-Ready Pieces
              </h3>
            </div>
            <span className="text-[#23483E] dark:text-[#C2AB95]">
              {weatherStatus?.available === false ? (
                <AtelierCloudOffIcon className="w-4 h-4" />
              ) : (
                renderWeatherIcon(weatherSuggestions[0]?.type, weatherSuggestions[0]?.title)
              )}
            </span>
          </div>

          {weatherStatus?.available === false && weatherSuggestions.length === 0 ? (
            <div className="p-3.5 rounded-[3px] bg-[#F5F1E8] dark:bg-[#1A1815] border border-[#EFEAE0] dark:border-[#343B36] text-xs text-[#A68B72] dark:text-[#B8A99A]">
              {weatherStatus.message || 'Weather feed temporarily unavailable — outfit curated from your wardrobe fit.'}
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {weatherSuggestions.map((ws) => {
                const imgUrl = ws.image_url ? resolveImageUrl(ws.image_url) : null;
                return (
                  <div
                    key={ws.id}
                    onClick={() => ws.is_owned && ws.clothing_id && navigate(`/wardrobe/${ws.clothing_id}`)}
                    className={`rounded-[3px] border p-3.5 flex items-start gap-3 transition-colors ${
                      ws.is_owned
                        ? 'bg-[#F5F1E8] dark:bg-[#1A1815] border-[#EFEAE0] dark:border-[#343B36] cursor-pointer hover:border-[#526052]'
                        : 'bg-[#FFFFFF] dark:bg-[#25221F] border-[#EFEAE0] dark:border-[#343B36]'
                    }`}
                  >
                    <SuggestionThumb
                      imageUrl={imgUrl}
                      alt={ws.title}
                      sizeClass="w-11 h-11"
                      fallback={renderWeatherIcon(ws.type || ws.weather_trigger, ws.title)}
                    />
                    <div className="space-y-1 flex-1 min-w-0">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-serif font-medium text-[#232923] dark:text-[#F5F1E8]">
                          {ws.title}
                        </span>
                        <span
                          className={`text-[9px] font-sans uppercase tracking-[0.1em] px-1.5 py-0.5 rounded-[2px] shrink-0 ${
                            ws.is_owned
                              ? 'bg-[#526052]/15 text-[#526052] dark:text-[#9CB39C]'
                              : 'bg-[#23483E]/12 text-[#23483E] dark:text-[#C2AB95]'
                          }`}
                        >
                          {ws.is_owned ? 'From Wardrobe' : 'Recommended'}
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

      {/* 2. SUGGESTED ACCESSORIES (Watch, Chain, Bag + Finishing Touches) */}
      {complements.length > 0 && (
        <section className="rounded-[4px] bg-[#FFFFFF] dark:bg-[#211E1B] border border-[#EFEAE0] dark:border-[#343B36] p-5 sm:p-6 space-y-4">
          <div className="flex items-center justify-between border-b border-[#EFEAE0] dark:border-[#343B36] pb-3">
            <div>
              <span className="text-[10px] font-sans font-bold uppercase tracking-[0.2em] text-[#23483E] dark:text-[#C2AB95] block">
                SUGGESTED ACCESSORIES
              </span>
              <h3 className="text-lg sm:text-xl font-serif text-[#232923] dark:text-[#F5F1E8] mt-0.5">
                Watch, Chain &amp; Bag Pairings
              </h3>
            </div>
            <span className="text-[#A68B72] dark:text-[#C2AB95]">
              <AtelierWatchIcon className="w-4 h-4" />
            </span>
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
                      ? 'bg-[#F5F1E8] dark:bg-[#1A1815] border-[#EFEAE0] dark:border-[#343B36] hover:border-[#526052] cursor-pointer'
                      : 'bg-[#FFFFFF] dark:bg-[#25221F] border-dashed border-[#EFEAE0] dark:border-[#343B36]'
                  }`}
                >
                  <div className="flex items-start gap-3">
                    <SuggestionThumb
                      imageUrl={imgUrl}
                      alt={comp.name}
                      sizeClass="w-12 h-12"
                      fallback={renderAccessoryIcon(comp.article_type, comp.name)}
                    />

                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <span
                          className={`text-[9px] font-sans uppercase tracking-[0.12em] px-1.5 py-0.5 rounded-[2px] ${
                            comp.is_owned
                              ? 'bg-[#526052]/15 text-[#526052] dark:text-[#9CB39C]'
                              : 'bg-[#23483E]/12 text-[#23483E] dark:text-[#C2AB95]'
                          }`}
                        >
                          {comp.is_owned
                            ? 'From Wardrobe'
                            : comp.suggestion_type === 'contextual_product'
                            ? 'Finishing Note'
                            : 'Suggested'}
                        </span>
                      </div>
                      <h4 className="text-xs font-serif font-medium text-[#232923] dark:text-[#F5F1E8] truncate">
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

      {/* 3. WARDROBE GAPS & VERIFIED SHOPPING (Only renders configured/populated sections) */}
      {(wardrobeGaps.length > 0 || showLiveProducts) && (
        <div className={`grid grid-cols-1 ${wardrobeGaps.length > 0 && showLiveProducts ? 'lg:grid-cols-2' : ''} gap-4`}>
          {wardrobeGaps.length > 0 && (
            <section className="rounded-[4px] bg-[#FFFFFF] dark:bg-[#211E1B] border border-[#EFEAE0] dark:border-[#343B36] p-5 space-y-3.5">
              <div className="flex items-center justify-between border-b border-[#EFEAE0] dark:border-[#343B36] pb-2.5">
                <div className="flex items-center gap-2.5">
                  <span className="text-[#23483E] dark:text-[#C2AB95]">
                    <AtelierGapRulerIcon className="w-4 h-4" />
                  </span>
                  <div>
                    <span className="text-[10px] font-sans font-bold uppercase tracking-[0.2em] text-[#23483E] dark:text-[#C2AB95] block">
                      WARDROBE GAPS
                    </span>
                    <h3 className="text-base font-serif text-[#232923] dark:text-[#F5F1E8]">
                      Pieces That Unlock More Outfits
                    </h3>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => navigate('/insights?tab=gaps')}
                  className="text-[10px] font-sans uppercase tracking-[0.12em] text-[#23483E] dark:text-[#C2AB95] hover:underline flex items-center gap-1 cursor-pointer"
                >
                  <span>Full Studio</span>
                  <AtelierArrowRightIcon className="w-3 h-3" />
                </button>
              </div>

              <div className="space-y-2.5">
                {wardrobeGaps.map((g, idx) => (
                  <div
                    key={g.gap_id || idx}
                    className="p-3 rounded-[3px] bg-[#F5F1E8] dark:bg-[#1A1815] border border-[#EFEAE0] dark:border-[#343B36] space-y-1"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-serif font-medium text-[#232923] dark:text-[#F5F1E8]">
                        {g.title}
                      </span>
                      <span className="text-[9px] font-sans uppercase tracking-[0.12em] text-[#23483E]">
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

          {showLiveProducts && (
            <section className="rounded-[4px] bg-[#FFFFFF] dark:bg-[#211E1B] border border-[#EFEAE0] dark:border-[#343B36] p-5 space-y-3.5">
              <div className="flex items-center justify-between border-b border-[#EFEAE0] dark:border-[#343B36] pb-2.5">
                <div>
                  <span className="text-[10px] font-sans font-bold uppercase tracking-[0.2em] text-[#23483E] dark:text-[#C2AB95] block">
                    DISCOVER PRODUCTS
                  </span>
                  <h3 className="text-base font-serif text-[#232923] dark:text-[#F5F1E8]">
                    Verified Matches
                  </h3>
                </div>
                <span className="text-[#A68B72] dark:text-[#C2AB95]">
                  <AtelierBagIcon className="w-4 h-4" />
                </span>
              </div>

              <div className="space-y-2.5">
                {discoverProducts.slice(0, 3).map((prod) => (
                  <a
                    key={prod.id}
                    href={prod.product_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="p-3 rounded-[3px] bg-[#F5F1E8] dark:bg-[#1A1815] border border-[#EFEAE0] dark:border-[#343B36] hover:border-[#23483E] flex items-center gap-3 transition-colors"
                  >
                    {prod.image_url && (
                      <img
                        src={prod.image_url}
                        alt={prod.title}
                        onError={(e) => {
                          e.currentTarget.style.display = 'none';
                        }}
                        className="w-11 h-11 rounded-[2px] object-cover border border-[#EFEAE0] shrink-0"
                      />
                    )}
                    <div className="flex-1 min-w-0">
                      <p className="text-xs font-serif text-[#232923] dark:text-[#F5F1E8] truncate">
                        {prod.title}
                      </p>
                      <p className="text-[10px] font-sans text-[#23483E] dark:text-[#C2AB95]">
                        {prod.brand} · {prod.currency === 'INR' ? '₹' : '$'}
                        {prod.price.toLocaleString()}
                      </p>
                    </div>
                  </a>
                ))}
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
};
