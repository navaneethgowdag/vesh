import React, { useState, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion, useReducedMotion } from 'framer-motion';
import {
  ArrowRight,
  Menu,
  X,
  Check,
} from 'lucide-react';
import { Button } from '../components/ui/Button';
import { TailorBirdLogo } from '../components/brand/TailorBirdLogo';
import { useApp } from '../context/AppContext';

export const Landing: React.FC = () => {
  const navigate = useNavigate();
  const { isAuthenticated } = useApp();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const shouldReduceMotion = useReducedMotion();
  const [pointerOffset, setPointerOffset] = useState({ x: 0, y: 0 });
  const heroRef = useRef<HTMLElement | null>(null);

  const handleHeroPointerMove = (e: React.PointerEvent<HTMLElement>) => {
    if (shouldReduceMotion || e.pointerType === 'touch' || !heroRef.current) return;
    const rect = heroRef.current.getBoundingClientRect();
    const nx = ((e.clientX - rect.left) / rect.width - 0.5) * 2;
    const ny = ((e.clientY - rect.top) / rect.height - 0.5) * 2;
    setPointerOffset({ x: nx * 10, y: ny * 8 });
  };

  const resetPointer = () => {
    if (!shouldReduceMotion) setPointerOffset({ x: 0, y: 0 });
  };

  const occasionCards = [
    {
      title: 'Executive & Office',
      subtitle: 'Boardroom Polish',
      image: 'https://images.unsplash.com/photo-1507679799987-c73779587ccf?auto=format&fit=crop&w=800&q=85',
      description: 'Structured silhouettes, restrained palettes, and tailored balance designed for leadership and presence.',
      tag: 'Office · Presentation',
    },
    {
      title: 'Casual Outing',
      subtitle: 'Effortless Ease',
      image: 'https://images.unsplash.com/photo-1490481651871-ab68de25d43d?auto=format&fit=crop&w=800&q=85',
      description: 'Relaxed trousers, artisanal knitwear, and thoughtful layers made for cafe catch-ups and gallery strolls.',
      tag: 'Daytime · Weekend',
    },
    {
      title: 'Global Travel',
      subtitle: 'Transit & Motion',
      image: 'https://images.unsplash.com/photo-1485230895905-ec40ba36b9bc?auto=format&fit=crop&w=800&q=85',
      description: 'Wrinkle-resilient textiles, modular temperature layering, and comfortable closed footwear ready for any timezone.',
      tag: 'Airport · Exploration',
    },
    {
      title: 'Ceremonial & Wedding',
      subtitle: 'Heritage Elegance',
      image: 'https://images.unsplash.com/photo-1610030469983-98e550d6193c?auto=format&fit=crop&w=800&q=85',
      description: 'Rich handlooms, regal sherwanis, and handcrafted sarees honoring deep ceremonial heritage.',
      tag: 'Weddings · Festivals',
    },
    {
      title: 'Evening Gala & Party',
      subtitle: 'Nocturne Glamour',
      image: 'https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?auto=format&fit=crop&w=800&q=85',
      description: 'Architectural cuts, deep jewel tones, and statement outerwear curated for nightfall celebrations.',
      tag: 'Cocktail · Gala',
    },
  ];

  const revealProps = shouldReduceMotion
    ? {}
    : {
        initial: { opacity: 0, y: 18 },
        whileInView: { opacity: 1, y: 0 },
        viewport: { once: true, margin: '-60px' },
        transition: { duration: 0.55, ease: [0.16, 1, 0.3, 1] as const },
      };

  return (
    <div className="min-h-screen bg-[#FAFAF7] dark:bg-[#171614] text-[#20231F] dark:text-[#F2EFE9] font-sans transition-colors duration-200">
      {/* NAVIGATION BAR */}
      <header className="sticky top-0 z-50 bg-[#FAFAF7]/92 dark:bg-[#171614]/92 backdrop-blur-md border-b border-[#DFE2DB] dark:border-[#302E29]">
        <div className="max-w-7xl mx-auto px-6 h-[72px] flex items-center justify-between">
          <nav className="hidden lg:flex items-center gap-7 text-[13px] font-medium text-[#747970] dark:text-[#A3A098]">
            <a href="#wardrobe" className="hover:text-[#20231F] dark:hover:text-[#F2EFE9] transition-colors">
              Wardrobe
            </a>
            <a href="#features" className="hover:text-[#20231F] dark:hover:text-[#F2EFE9] transition-colors">
              Features
            </a>
            <a href="#how-it-works" className="hover:text-[#20231F] dark:hover:text-[#F2EFE9] transition-colors">
              How It Works
            </a>
          </nav>

          <TailorBirdLogo
            size="md"
            onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
          />

          <div className="hidden lg:flex items-center gap-7">
            <nav className="flex items-center gap-7 text-[13px] font-medium text-[#747970] dark:text-[#A3A098]">
              <a href="#occasions" className="hover:text-[#20231F] dark:hover:text-[#F2EFE9] transition-colors">
                Occasions
              </a>
              <a href="#smart-shopping" className="hover:text-[#20231F] dark:hover:text-[#F2EFE9] transition-colors">
                Gap Guide
              </a>
            </nav>

            <div className="h-4 w-[1px] bg-[#DFE2DB] dark:bg-[#302E29]" />

            <div className="flex items-center gap-3">
              {isAuthenticated ? (
                <button
                  onClick={() => navigate('/daily-fit')}
                  className="inline-flex items-center gap-2 px-5 py-2 rounded-[3px] bg-[#20231F] dark:bg-[#F2EFE9] text-[#FAFAF7] dark:text-[#20231F] text-xs font-semibold hover:bg-[#52664A] dark:hover:bg-white transition-colors duration-150 cursor-pointer"
                >
                  <span>Open App</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              ) : (
                <>
                  <button
                    onClick={() => navigate('/login')}
                    className="text-xs font-semibold text-[#20231F] dark:text-[#F2EFE9] hover:text-[#52664A] dark:hover:text-[#78916C] transition-colors px-2.5 py-1.5 cursor-pointer"
                  >
                    Sign In
                  </button>
                  <button
                    onClick={() => navigate('/signup')}
                    className="inline-flex items-center px-5 py-2 rounded-[3px] border border-[#20231F] dark:border-[#F2EFE9] text-[#20231F] dark:text-[#F2EFE9] text-xs font-semibold hover:bg-[#20231F] hover:text-[#FAFAF7] dark:hover:bg-[#F2EFE9] dark:hover:text-[#20231F] transition-all duration-150 cursor-pointer"
                  >
                    Get Started
                  </button>
                </>
              )}
            </div>
          </div>

          <div className="flex lg:hidden items-center gap-2">
            <button
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              className="p-2 rounded-[3px] text-[#20231F] dark:text-[#F2EFE9] hover:bg-black/5 dark:hover:bg-white/5 transition-colors cursor-pointer"
              aria-label="Toggle navigation menu"
            >
              {mobileMenuOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
            </button>
          </div>
        </div>

        {mobileMenuOpen && (
          <div className="lg:hidden bg-[#FFFFFF] dark:bg-[#1C1B18] border-b border-[#DFE2DB] dark:border-[#302E29] px-6 py-6 space-y-5 shadow-soft-lg">
            <nav className="flex flex-col space-y-3 text-sm font-medium text-[#747970] dark:text-[#A3A098]">
              <a href="#wardrobe" onClick={() => setMobileMenuOpen(false)} className="hover:text-[#20231F] dark:hover:text-[#F2EFE9] py-1">
                Wardrobe
              </a>
              <a href="#features" onClick={() => setMobileMenuOpen(false)} className="hover:text-[#20231F] dark:hover:text-[#F2EFE9] py-1">
                Features
              </a>
              <a href="#how-it-works" onClick={() => setMobileMenuOpen(false)} className="hover:text-[#20231F] dark:hover:text-[#F2EFE9] py-1">
                How It Works
              </a>
              <a href="#occasions" onClick={() => setMobileMenuOpen(false)} className="hover:text-[#20231F] dark:hover:text-[#F2EFE9] py-1">
                Occasions
              </a>
              <a href="#smart-shopping" onClick={() => setMobileMenuOpen(false)} className="hover:text-[#20231F] dark:hover:text-[#F2EFE9] py-1">
                Gap Guide
              </a>
            </nav>

            <div className="pt-4 border-t border-[#DFE2DB] dark:border-[#302E29] flex flex-col gap-2.5">
              {isAuthenticated ? (
                <Button
                  variant="primary"
                  size="md"
                  onClick={() => {
                    setMobileMenuOpen(false);
                    navigate('/daily-fit');
                  }}
                  className="w-full"
                >
                  Open App
                </Button>
              ) : (
                <>
                  <button
                    onClick={() => {
                      setMobileMenuOpen(false);
                      navigate('/login');
                    }}
                    className="w-full py-2.5 rounded-[3px] text-center text-xs font-semibold text-[#20231F] dark:text-[#F2EFE9] border border-[#DFE2DB] dark:border-[#302E29]"
                  >
                    Sign In
                  </button>
                  <button
                    onClick={() => {
                      setMobileMenuOpen(false);
                      navigate('/signup');
                    }}
                    className="w-full py-2.5 rounded-[3px] text-center text-xs font-semibold bg-[#20231F] text-[#FAFAF7] dark:bg-[#F2EFE9] dark:text-[#20231F]"
                  >
                    Get Started
                  </button>
                </>
              )}
            </div>
          </div>
        )}
      </header>

      {/* HERO SECTION */}
      <section
        ref={heroRef}
        onPointerMove={handleHeroPointerMove}
        onPointerLeave={resetPointer}
        className="relative max-w-7xl mx-auto px-6 pt-12 sm:pt-20 lg:pt-24 pb-20 sm:pb-28 overflow-hidden"
      >
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-16 items-center">
          {/* Asymmetric Left Column: Editorial Typography & CTAs */}
          <div className="lg:col-span-6 space-y-7">
              <motion.p
                initial={shouldReduceMotion ? false : { opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
                className="text-xs font-semibold tracking-wide text-[#52664A] dark:text-[#78916C]"
              >
                Personal Wardrobe &amp; Outfit Planner
              </motion.p>

              <h1 className="font-display text-[38px] sm:text-5xl xl:text-[58px] font-semibold text-[#20231F] dark:text-[#F2EFE9] tracking-[-0.025em] leading-[1.06]">
                <motion.span
                  className="block"
                  initial={shouldReduceMotion ? false : { opacity: 0, y: 16 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.5, delay: 0.05, ease: [0.16, 1, 0.3, 1] }}
                >
                  Your clothes.
                </motion.span>
                <motion.span
                  className="block mt-1"
                  initial={shouldReduceMotion ? false : { opacity: 0, y: 16 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.5, delay: 0.12, ease: [0.16, 1, 0.3, 1] }}
                >
                  Your style.
                </motion.span>
                <motion.span
                  className="block font-editorial italic font-normal text-[#52664A] dark:text-[#78916C] mt-1"
                  initial={shouldReduceMotion ? false : { opacity: 0, y: 16 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.5, delay: 0.19, ease: [0.16, 1, 0.3, 1] }}
                >
                  Already in your wardrobe.
                </motion.span>
              </h1>

              <motion.p
                initial={shouldReduceMotion ? false : { opacity: 0, y: 14 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.5, delay: 0.24, ease: [0.16, 1, 0.3, 1] }}
                className="text-base sm:text-lg text-[#747970] dark:text-[#A3A098] max-w-lg leading-relaxed"
              >
                Organize the clothes you own, discover new outfit combinations and plan what to wear every day.
              </motion.p>

            <motion.div
              initial={shouldReduceMotion ? false : { opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5, delay: 0.28, ease: [0.16, 1, 0.3, 1] }}
              className="pt-1 flex flex-col sm:flex-row items-stretch sm:items-center gap-3.5"
            >
              <button
                onClick={() => navigate(isAuthenticated ? '/daily-fit' : '/signup')}
                className="inline-flex items-center justify-center gap-3 px-7 py-3.5 rounded-[3px] bg-[#20231F] dark:bg-[#F2EFE9] text-[#FAFAF7] dark:text-[#20231F] text-xs font-semibold hover:bg-[#52664A] dark:hover:bg-white transition-all duration-150 active:scale-[0.98] cursor-pointer group"
              >
                <span>{isAuthenticated ? 'See Today’s Outfit' : 'Get Started Free'}</span>
                <ArrowRight className="w-4 h-4 transition-transform duration-150 group-hover:translate-x-1" />
              </button>
              <button
                onClick={() => navigate(isAuthenticated ? '/wardrobe' : '/login')}
                className="inline-flex items-center justify-center px-7 py-3.5 rounded-[3px] border border-[#20231F] dark:border-[#F2EFE9] text-[#20231F] dark:text-[#F2EFE9] text-xs font-semibold hover:bg-[#EAECE7] dark:hover:bg-[#24221F] transition-all duration-150 active:scale-[0.98] cursor-pointer"
              >
                {isAuthenticated ? 'Open Wardrobe' : 'Sign In'}
              </button>
            </motion.div>

            <div className="pt-7 border-t border-[#DFE2DB] dark:border-[#302E29] grid grid-cols-3 gap-6">
              <div>
                <p className="text-2xl font-serif font-medium text-[#20231F] dark:text-[#F2EFE9]">100%</p>
                <p className="text-xs text-[#747970] dark:text-[#A3A098] mt-0.5">
                  Your real owned clothes
                </p>
              </div>
              <div>
                <p className="text-2xl font-serif font-medium text-[#52664A] dark:text-[#78916C]">7-Day</p>
                <p className="text-xs text-[#747970] dark:text-[#A3A098] mt-0.5">
                  Non-repeating tops
                </p>
              </div>
              <div>
                <p className="text-2xl font-serif font-medium text-[#52664A] dark:text-[#78916C]">Live</p>
                <p className="text-xs text-[#747970] dark:text-[#A3A098] mt-0.5">
                  Weather &amp; calendar sync
                </p>
              </div>
            </div>
          </div>

          {/* Right Column: Wardrobe Collection -> Coordinated Outfit Composition */}
          <div className="lg:col-span-6 relative mt-4 lg:mt-0">
            <div className="relative mx-auto max-w-xl lg:max-w-none space-y-4">
              {/* Main Organized Wardrobe Rail & Collection */}
              <motion.div
                initial={shouldReduceMotion ? false : { opacity: 0, y: 18 }}
                animate={{
                  opacity: 1,
                  y: 0,
                  x: pointerOffset.x * -0.35,
                }}
                transition={{ duration: 0.6, ease: [0.16, 1, 0.3, 1] }}
                className="relative rounded-[4px] overflow-hidden border border-[#DFE2DB] dark:border-[#302E29] aspect-[16/10] bg-[#EAECE7] dark:bg-[#201E1B]"
              >
                <img
                  src="https://images.unsplash.com/photo-1558769132-cb1aea458c5e?auto=format&fit=crop&w=1200&q=85"
                  alt="Organized wardrobe clothing collection on minimalist rail"
                  className="w-full h-full object-cover"
                  loading="eager"
                  decoding="async"
                  fetchPriority="high"
                />
                <div className="absolute inset-0 bg-gradient-to-t from-[#20231F]/65 via-transparent to-transparent" />
                <div className="absolute bottom-4 left-4 right-4 flex items-end justify-between text-white">
                  <div>
                    <span className="text-[11px] font-medium text-white/85 block">
                      From your organized closet
                    </span>
                    <p className="text-base sm:text-lg font-display font-semibold text-white">
                      Shirts, trousers, dresses, jackets &amp; footwear
                    </p>
                  </div>
                </div>
              </motion.div>

              {/* Coordinated Outfit Strip: Top -> Bottom -> Shoes */}
              <motion.div
                initial={shouldReduceMotion ? false : { opacity: 0, y: 20 }}
                animate={{
                  opacity: 1,
                  y: pointerOffset.y * 0.35,
                  x: pointerOffset.x * 0.45,
                }}
                transition={{ duration: 0.6, delay: 0.14, ease: [0.16, 1, 0.3, 1] }}
                className="grid grid-cols-3 gap-3"
              >
                {[
                  {
                    slot: '1 · Top',
                    label: 'White Cotton Shirt',
                    img: 'https://images.unsplash.com/photo-1596755094514-f87e34085b2c?auto=format&fit=crop&w=500&q=80',
                  },
                  {
                    slot: '2 · Bottom',
                    label: 'Olive Tailored Trousers',
                    img: 'https://images.unsplash.com/photo-1624378439575-d8705ad7ae80?auto=format&fit=crop&w=500&q=80',
                  },
                  {
                    slot: '3 · Shoes',
                    label: 'Brown Leather Loafers',
                    img: 'https://images.unsplash.com/photo-1549298916-b41d501d3772?auto=format&fit=crop&w=500&q=80',
                  },
                ].map((piece) => (
                  <div
                    key={piece.slot}
                    className="group rounded-[4px] bg-white dark:bg-[#201E1B] border border-[#DFE2DB] dark:border-[#302E29] overflow-hidden"
                  >
                    <div className="aspect-[4/3] bg-[#EAECE7] dark:bg-[#24221F] overflow-hidden relative">
                      <img
                        src={piece.img}
                        alt={piece.label}
                        className="w-full h-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                        loading="eager"
                        decoding="async"
                      />
                      <span className="absolute top-1.5 left-1.5 px-1.5 py-0.5 rounded-[2px] bg-[#FAFAF7]/92 dark:bg-[#171614]/90 text-[#52664A] dark:text-[#78916C] text-[10px] font-semibold">
                        {piece.slot}
                      </span>
                    </div>
                    <p className="px-2.5 py-2 text-xs font-medium text-[#20231F] dark:text-[#F2EFE9] truncate">
                      {piece.label}
                    </p>
                  </div>
                ))}
              </motion.div>
            </div>
          </div>
        </div>
      </section>

      {/* SECTION 2 — HOW IT WORKS */}
      <section id="how-it-works" className="border-t border-[#DFE2DB] dark:border-[#302E29] bg-[#FFFFFF] dark:bg-[#1C1B18] py-20 sm:py-28 transition-colors">
        <motion.div {...revealProps} className="max-w-7xl mx-auto px-6">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-16 items-center">
            <div className="lg:col-span-5 space-y-5">
              <p className="text-xs font-semibold text-[#52664A] dark:text-[#78916C]">Philosophy</p>
              <h2 className="font-serif text-3xl sm:text-4xl lg:text-[42px] font-medium text-[#20231F] dark:text-[#F2EFE9] leading-[1.12]">
                Start with what you{' '}
                <span className="italic font-normal text-[#52664A] dark:text-[#78916C]">already own.</span>
              </h2>
              <p className="text-sm sm:text-base text-[#747970] dark:text-[#A3A098] leading-relaxed">
                Most closets hold great pieces that go unworn. Upload photos once to build a searchable digital closet, unlock fresh outfit pairings, and save time every morning.
              </p>
            </div>

            <div className="lg:col-span-7 grid grid-cols-1 sm:grid-cols-2 gap-6">
              <div className="p-7 rounded-[4px] bg-[#FAFAF7] dark:bg-[#24221F] border border-[#DFE2DB] dark:border-[#302E29] space-y-2.5">
                <span className="font-serif text-2xl font-medium text-[#52664A] dark:text-[#78916C]">Wear More</span>
                <h3 className="text-base font-semibold text-[#20231F] dark:text-[#F2EFE9]">
                  Rotate Every Piece
                </h3>
                <p className="text-xs text-[#747970] dark:text-[#A3A098] leading-relaxed">
                  Smart rotation keeps tops fresh day-to-day and prioritizes garments sitting untouched in your closet.
                </p>
              </div>

              <div className="p-7 rounded-[4px] bg-[#FAFAF7] dark:bg-[#24221F] border border-[#DFE2DB] dark:border-[#302E29] space-y-2.5">
                <span className="font-serif text-2xl font-medium text-[#52664A] dark:text-[#78916C]">Zero Guesswork</span>
                <h3 className="text-base font-semibold text-[#20231F] dark:text-[#F2EFE9]">
                  Ready Every Morning
                </h3>
                <p className="text-xs text-[#747970] dark:text-[#A3A098] leading-relaxed">
                  Wake up to a complete outfit matched to your day&apos;s meetings, dress code, and local forecast.
                </p>
              </div>
            </div>
          </div>
        </motion.div>
      </section>

      {/* SECTION 3 — DIGITAL WARDROBE */}
      <section id="wardrobe" className="border-t border-[#DFE2DB] dark:border-[#302E29] bg-[#FAFAF7] dark:bg-[#171614] py-20 sm:py-28 transition-colors">
        <motion.div {...revealProps} className="max-w-7xl mx-auto px-6 space-y-12">
          <div className="max-w-2xl space-y-2.5">
            <p className="text-xs font-semibold text-[#52664A] dark:text-[#78916C]">Digital Closet</p>
            <h2 className="font-serif text-3xl sm:text-4xl lg:text-[42px] font-medium text-[#20231F] dark:text-[#F2EFE9] leading-[1.12]">
              Everything you own,{' '}
              <span className="italic font-normal text-[#52664A] dark:text-[#78916C]">
                organized.
              </span>
            </h2>
            <p className="text-sm sm:text-base text-[#747970] dark:text-[#A3A098] leading-relaxed">
              Tag pieces by category, color, season, and occasion in seconds.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-7">
            <div className="group space-y-4">
              <div className="aspect-[4/5] rounded-[4px] overflow-hidden border border-[#DFE2DB] dark:border-[#302E29] bg-[#EAECE7] dark:bg-[#201E1B]">
                <img
                  src="https://images.unsplash.com/photo-1591047139829-d91aecb6caea?auto=format&fit=crop&w=700&q=80"
                  alt="Garment tagging"
                  loading="lazy"
                  decoding="async"
                  className="w-full h-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                />
              </div>
              <div className="space-y-1">
                <h3 className="font-serif text-2xl font-medium text-[#20231F] dark:text-[#F2EFE9]">
                  Instant Garment Tagging
                </h3>
                <p className="text-xs text-[#747970] dark:text-[#A3A098] leading-relaxed">
                  Detects category, color, pattern, and suitable occasions automatically from your photo.
                </p>
              </div>
            </div>

            <div className="group space-y-4">
              <div className="aspect-[4/5] rounded-[4px] overflow-hidden border border-[#DFE2DB] dark:border-[#302E29] bg-[#EAECE7] dark:bg-[#201E1B]">
                <img
                  src="https://images.unsplash.com/photo-1445205170230-053b83016050?auto=format&fit=crop&w=700&q=80"
                  alt="Occasion Vault"
                  loading="lazy"
                  decoding="async"
                  className="w-full h-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                />
              </div>
              <div className="space-y-1">
                <h3 className="font-serif text-2xl font-medium text-[#20231F] dark:text-[#F2EFE9]">
                  Occasion Vault
                </h3>
                <p className="text-xs text-[#747970] dark:text-[#A3A098] leading-relaxed">
                  Reserve delicate silks, formalwear, and wedding pieces so everyday plans keep them protected.
                </p>
              </div>
            </div>

            <div className="group space-y-4">
              <div className="aspect-[4/5] rounded-[4px] overflow-hidden border border-[#DFE2DB] dark:border-[#302E29] bg-[#EAECE7] dark:bg-[#201E1B]">
                <img
                  src="https://images.unsplash.com/photo-1549298916-b41d501d3772?auto=format&fit=crop&w=700&q=80"
                  alt="Wear and laundry tracking"
                  loading="lazy"
                  decoding="async"
                  className="w-full h-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                />
              </div>
              <div className="space-y-1">
                <h3 className="font-serif text-2xl font-medium text-[#20231F] dark:text-[#F2EFE9]">
                  Wear &amp; Laundry Log
                </h3>
                <p className="text-xs text-[#747970] dark:text-[#A3A098] leading-relaxed">
                  Log what you wore in one tap and automatically skip items currently in the wash.
                </p>
              </div>
            </div>
          </div>
        </motion.div>
      </section>

      {/* SECTION 4 — SMART STYLING */}
      <section id="features" className="border-t border-[#DFE2DB] dark:border-[#302E29] bg-[#FFFFFF] dark:bg-[#1C1B18] py-20 sm:py-28 transition-colors">
        <motion.div {...revealProps} className="max-w-7xl mx-auto px-6">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-16 items-center">
            <div className="lg:col-span-6 space-y-7">
              <div className="space-y-3">
                <p className="text-xs font-semibold text-[#52664A] dark:text-[#78916C]">Daily &amp; Weekly Styling</p>
                <h2 className="font-serif text-3xl sm:text-4xl lg:text-[42px] font-medium text-[#20231F] dark:text-[#F2EFE9] leading-[1.12]">
                  Built for real schedules{' '}
                  <span className="italic font-normal text-[#52664A] dark:text-[#78916C]">
                    and real weather.
                  </span>
                </h2>
                <p className="text-sm sm:text-base text-[#747970] dark:text-[#A3A098] leading-relaxed">
                  Every outfit balances color harmony, local temperature, and your calendar events using pieces from your own closet.
                </p>
              </div>

              <div className="space-y-4">
                <div className="flex items-start gap-3">
                  <div className="w-6 h-6 rounded-full bg-[#52664A]/12 text-[#52664A] dark:text-[#78916C] flex items-center justify-center mt-0.5 shrink-0">
                    <Check className="w-3.5 h-3.5" />
                  </div>
                  <div>
                    <h4 className="text-sm font-semibold text-[#20231F] dark:text-[#F2EFE9]">
                      Weather-Aware Layering
                    </h4>
                    <p className="text-xs text-[#747970] dark:text-[#A3A098] mt-0.5">
                      Accounts for live temperature, wind, and rain before picking fabrics and outerwear.
                    </p>
                  </div>
                </div>

                <div className="flex items-start gap-3">
                  <div className="w-6 h-6 rounded-full bg-[#52664A]/12 text-[#52664A] dark:text-[#78916C] flex items-center justify-center mt-0.5 shrink-0">
                    <Check className="w-3.5 h-3.5" />
                  </div>
                  <div>
                    <h4 className="text-sm font-semibold text-[#20231F] dark:text-[#F2EFE9]">
                      Calendar &amp; Dress-Code Matching
                    </h4>
                    <p className="text-xs text-[#747970] dark:text-[#A3A098] mt-0.5">
                      Reads your calendar events and weekly routine so Monday office meetings never look like weekend loungewear.
                    </p>
                  </div>
                </div>

                <div className="flex items-start gap-3">
                  <div className="w-6 h-6 rounded-full bg-[#52664A]/12 text-[#52664A] dark:text-[#78916C] flex items-center justify-center mt-0.5 shrink-0">
                    <Check className="w-3.5 h-3.5" />
                  </div>
                  <div>
                    <h4 className="text-sm font-semibold text-[#20231F] dark:text-[#F2EFE9]">
                      7-Day Non-Repeating Tops
                    </h4>
                    <p className="text-xs text-[#747970] dark:text-[#A3A098] mt-0.5">
                      Plans all seven days together so shirts never repeat back-to-back across your week.
                    </p>
                  </div>
                </div>
              </div>
            </div>

            <div className="lg:col-span-6 bg-[#FAFAF7] dark:bg-[#24221F] border border-[#DFE2DB] dark:border-[#302E29] rounded-[4px] p-7">
              <div className="border-b border-[#DFE2DB] dark:border-[#302E29] pb-4 mb-5 flex items-center justify-between">
                <div>
                  <span className="text-xs font-medium text-[#52664A] dark:text-[#78916C]">
                    Sample Breakdown
                  </span>
                  <p className="font-serif font-medium text-2xl text-[#20231F] dark:text-[#F2EFE9]">
                    Smart Casual Look
                  </p>
                </div>
                <span className="px-3 py-1 bg-[#20231F] dark:bg-[#F2EFE9] text-[#FAFAF7] dark:text-[#20231F] text-xs font-semibold tabular-nums rounded-[2px]">
                  94% Match
                </span>
              </div>

              <div className="space-y-3">
                <div className="p-3.5 bg-white dark:bg-[#1C1B18] border border-[#DFE2DB] dark:border-[#302E29] rounded-[3px] flex items-center justify-between text-xs">
                  <span className="text-[#747970] dark:text-[#A3A098]">Color Balance</span>
                  <span className="font-semibold text-[#20231F] dark:text-[#F2EFE9]">
                    Navy &amp; Camel (92%)
                  </span>
                </div>
                <div className="p-3.5 bg-white dark:bg-[#1C1B18] border border-[#DFE2DB] dark:border-[#302E29] rounded-[3px] flex items-center justify-between text-xs">
                  <span className="text-[#747970] dark:text-[#A3A098]">Weather Fit</span>
                  <span className="font-semibold text-[#20231F] dark:text-[#F2EFE9]">
                    18°C · Breathable Cotton
                  </span>
                </div>
                <div className="p-3.5 bg-white dark:bg-[#1C1B18] border border-[#DFE2DB] dark:border-[#302E29] rounded-[3px] flex items-center justify-between text-xs">
                  <span className="text-[#747970] dark:text-[#A3A098]">Occasion</span>
                  <span className="font-semibold text-[#20231F] dark:text-[#F2EFE9]">
                    Workday · Smart Casual
                  </span>
                </div>
              </div>
            </div>
          </div>
        </motion.div>
      </section>

      {/* SECTION 5 — EVERY OCCASION */}
      <section id="occasions" className="border-t border-[#DFE2DB] dark:border-[#302E29] bg-[#FAFAF7] dark:bg-[#171614] py-20 sm:py-28 transition-colors">
        <motion.div {...revealProps} className="max-w-7xl mx-auto px-6 space-y-12">
          <div className="max-w-2xl space-y-2.5">
            <p className="text-xs font-semibold text-[#52664A] dark:text-[#78916C]">Occasion Lookbook</p>
            <h2 className="font-serif text-3xl sm:text-4xl lg:text-[42px] font-medium text-[#20231F] dark:text-[#F2EFE9] leading-[1.12]">
              Ready for{' '}
              <span className="italic font-normal text-[#52664A] dark:text-[#78916C]">
                every occasion.
              </span>
            </h2>
            <p className="text-sm sm:text-base text-[#747970] dark:text-[#A3A098] leading-relaxed">
              From daily commutes to formal celebrations, get outfits matched to the occasion.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-7">
            {occasionCards.map((card, idx) => (
              <div key={idx} className="group space-y-3.5">
                <div className="aspect-[4/5] rounded-[4px] overflow-hidden border border-[#DFE2DB] dark:border-[#302E29] bg-[#EAECE7] dark:bg-[#201E1B] relative">
                  <img
                    src={card.image}
                    alt={card.title}
                    loading="lazy"
                    decoding="async"
                    className="w-full h-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                  />
                  <div className="absolute top-3 left-3 bg-[#20231F]/75 backdrop-blur-xs text-[#FAFAF7] text-[11px] font-medium px-2.5 py-1 rounded-[2px]">
                    {card.tag}
                  </div>
                </div>
                <div className="space-y-1">
                  <div className="flex items-baseline justify-between gap-2">
                    <h3 className="font-serif text-2xl font-medium text-[#20231F] dark:text-[#F2EFE9]">
                      {card.title}
                    </h3>
                    <span className="text-xs font-medium text-[#52664A] dark:text-[#78916C] shrink-0">
                      {card.subtitle}
                    </span>
                  </div>
                  <p className="text-xs text-[#747970] dark:text-[#A3A098] leading-relaxed">
                    {card.description}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </motion.div>
      </section>

      {/* SECTION 6 — SMARTER SHOPPING */}
      <section id="smart-shopping" className="border-t border-[#DFE2DB] dark:border-[#302E29] bg-[#FFFFFF] dark:bg-[#1C1B18] py-20 sm:py-28 transition-colors">
        <motion.div {...revealProps} className="max-w-7xl mx-auto px-6">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-16 items-center">
            <div className="lg:col-span-6 space-y-6">
              <p className="text-xs font-semibold text-[#52664A] dark:text-[#78916C]">Wardrobe Gap Guide</p>
              <h2 className="font-serif text-3xl sm:text-4xl lg:text-[42px] font-medium text-[#20231F] dark:text-[#F2EFE9] leading-[1.12]">
                Spot wardrobe gaps{' '}
                <span className="italic font-normal text-[#52664A] dark:text-[#78916C]">
                  before you shop.
                </span>
              </h2>
              <p className="text-sm sm:text-base text-[#747970] dark:text-[#A3A098] leading-relaxed">
                See which missing basics unlock the most new outfits with clothes you already have.
              </p>
              <div className="space-y-3 pt-1">
                <div className="p-4 bg-[#FAFAF7] dark:bg-[#24221F] border border-[#DFE2DB] dark:border-[#302E29] rounded-[4px]">
                  <h4 className="text-xs font-semibold text-[#20231F] dark:text-[#F2EFE9]">
                    Wardrobe Gap Analysis
                  </h4>
                  <p className="text-xs text-[#747970] dark:text-[#A3A098] mt-1">
                    Finds missing foundation garments that multiply your current outfit combinations.
                  </p>
                </div>
                <div className="p-4 bg-[#FAFAF7] dark:bg-[#24221F] border border-[#DFE2DB] dark:border-[#302E29] rounded-[4px]">
                  <h4 className="text-xs font-semibold text-[#20231F] dark:text-[#F2EFE9]">
                    Outfit Compatibility Check
                  </h4>
                  <p className="text-xs text-[#747970] dark:text-[#A3A098] mt-1">
                    Ask your wardrobe assistant how a prospective piece pairs with what you already own.
                  </p>
                </div>
              </div>
            </div>

            <div className="lg:col-span-6 relative">
              <div className="rounded-[4px] overflow-hidden border border-[#DFE2DB] dark:border-[#302E29] shadow-soft-lg aspect-[16/10] bg-[#EAECE7] dark:bg-[#201E1B]">
                <img
                  src="https://images.unsplash.com/photo-1441986300917-64674bd600d8?auto=format&fit=crop&w=900&q=80"
                  alt="Organized clothing rack"
                  loading="lazy"
                  decoding="async"
                  className="w-full h-full object-cover"
                />
              </div>
            </div>
          </div>
        </motion.div>
      </section>

      {/* SECTION 7 — FINAL CTA */}
      <section className="border-t border-[#DFE2DB] dark:border-[#302E29] bg-[#EAECE7]/65 dark:bg-[#171614] py-20 sm:py-28 text-center transition-colors">
        <motion.div {...revealProps} className="max-w-3xl mx-auto px-6 space-y-6">
          <h2 className="font-serif text-4xl sm:text-5xl font-medium text-[#20231F] dark:text-[#F2EFE9] leading-[1.08]">
            Ready to simplify{' '}
            <span className="italic font-normal text-[#52664A] dark:text-[#78916C]">
              getting dressed?
            </span>
          </h2>
          <p className="text-sm sm:text-base text-[#747970] dark:text-[#A3A098] max-w-lg mx-auto leading-relaxed">
            Create your digital wardrobe in minutes and get personalized outfits every day.
          </p>

          <div className="pt-2 flex flex-col sm:flex-row items-center justify-center gap-3.5">
            <button
              onClick={() => navigate(isAuthenticated ? '/daily-fit' : '/signup')}
              className="inline-flex items-center justify-center gap-3 px-8 py-3.5 rounded-[3px] bg-[#20231F] dark:bg-[#F2EFE9] text-[#FAFAF7] dark:text-[#20231F] text-xs font-semibold hover:bg-[#52664A] dark:hover:bg-white transition-all duration-150 active:scale-[0.98] cursor-pointer group"
            >
              <span>{isAuthenticated ? 'Open TailorBird' : 'Create Free Account'}</span>
              <ArrowRight className="w-4 h-4 transition-transform duration-150 group-hover:translate-x-1" />
            </button>
            {!isAuthenticated && (
              <button
                onClick={() => navigate('/login')}
                className="inline-flex items-center justify-center px-8 py-3.5 rounded-[3px] border border-[#20231F] dark:border-[#F2EFE9] text-[#20231F] dark:text-[#F2EFE9] text-xs font-semibold hover:bg-[#FFFFFF] dark:hover:bg-[#24221F] transition-all duration-150 active:scale-[0.98] cursor-pointer"
              >
                Sign In
              </button>
            )}
          </div>
        </motion.div>
      </section>

      {/* FOOTER */}
      <footer className="border-t border-[#DFE2DB] dark:border-[#302E29] py-12 bg-[#FFFFFF] dark:bg-[#171614] text-xs text-[#747970] dark:text-[#A3A098] transition-colors">
        <div className="max-w-7xl mx-auto px-6 space-y-8">
          <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-6 pb-6 border-b border-[#DFE2DB] dark:border-[#302E29]">
            <TailorBirdLogo size="sm" onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })} />
            <p className="text-xs text-[#747970] dark:text-[#A3A098] max-w-md">
              Personal wardrobe organizer, daily outfit planner, and weekly rotation assistant.
            </p>
          </div>

          <div className="flex flex-col sm:flex-row items-center justify-between gap-4 text-xs">
            <span>&copy; {new Date().getFullYear()} TailorBird. All rights reserved.</span>
            <div className="flex items-center gap-6">
              <a href="#wardrobe" className="hover:text-[#20231F] dark:hover:text-[#F2EFE9]">Wardrobe</a>
              <a href="#features" className="hover:text-[#20231F] dark:hover:text-[#F2EFE9]">Features</a>
              <a href="#occasions" className="hover:text-[#20231F] dark:hover:text-[#F2EFE9]">Occasions</a>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
};
