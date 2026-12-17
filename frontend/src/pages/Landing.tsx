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
    <div className="min-h-screen bg-[#F7F6F2] dark:bg-[#171614] text-[#222321] dark:text-[#F2EFE9] font-sans transition-colors duration-200">
      {/* NAVIGATION BAR */}
      <header className="sticky top-0 z-50 bg-[#F7F6F2]/92 dark:bg-[#171614]/92 backdrop-blur-md border-b border-[#DEDDD7] dark:border-[#302E29]">
        <div className="max-w-7xl mx-auto px-6 h-[72px] flex items-center justify-between">
          <nav className="hidden lg:flex items-center gap-7 text-[13px] font-medium text-[#73736D] dark:text-[#A3A098]">
            <a href="#wardrobe" className="hover:text-[#222321] dark:hover:text-[#F2EFE9] transition-colors">
              Wardrobe
            </a>
            <a href="#features" className="hover:text-[#222321] dark:hover:text-[#F2EFE9] transition-colors">
              Features
            </a>
            <a href="#how-it-works" className="hover:text-[#222321] dark:hover:text-[#F2EFE9] transition-colors">
              How It Works
            </a>
          </nav>

          <TailorBirdLogo
            size="md"
            onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
          />

          <div className="hidden lg:flex items-center gap-7">
            <nav className="flex items-center gap-7 text-[13px] font-medium text-[#73736D] dark:text-[#A3A098]">
              <a href="#occasions" className="hover:text-[#222321] dark:hover:text-[#F2EFE9] transition-colors">
                Occasions
              </a>
              <a href="#smart-shopping" className="hover:text-[#222321] dark:hover:text-[#F2EFE9] transition-colors">
                Gap Guide
              </a>
            </nav>

            <div className="h-4 w-[1px] bg-[#DEDDD7] dark:bg-[#302E29]" />

            <div className="flex items-center gap-3">
              {isAuthenticated ? (
                <button
                  onClick={() => navigate('/home')}
                  className="inline-flex items-center gap-2 px-5 py-2 rounded-[3px] bg-[#222321] dark:bg-[#F2EFE9] text-[#F7F6F2] dark:text-[#222321] text-xs font-semibold hover:bg-[#626B54] dark:hover:bg-white transition-colors duration-150 cursor-pointer"
                >
                  <span>Open App</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              ) : (
                <>
                  <button
                    onClick={() => navigate('/login')}
                    className="text-xs font-semibold text-[#222321] dark:text-[#F2EFE9] hover:text-[#626B54] dark:hover:text-[#8C967B] transition-colors px-2.5 py-1.5 cursor-pointer"
                  >
                    Sign In
                  </button>
                  <button
                    onClick={() => navigate('/signup')}
                    className="inline-flex items-center px-5 py-2 rounded-[3px] border border-[#222321] dark:border-[#F2EFE9] text-[#222321] dark:text-[#F2EFE9] text-xs font-semibold hover:bg-[#222321] hover:text-[#F7F6F2] dark:hover:bg-[#F2EFE9] dark:hover:text-[#222321] transition-all duration-150 cursor-pointer"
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
              className="p-2 rounded-[3px] text-[#222321] dark:text-[#F2EFE9] hover:bg-black/5 dark:hover:bg-white/5 transition-colors cursor-pointer"
              aria-label="Toggle navigation menu"
            >
              {mobileMenuOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
            </button>
          </div>
        </div>

        {mobileMenuOpen && (
          <div className="lg:hidden bg-[#FFFFFF] dark:bg-[#1C1B18] border-b border-[#DEDDD7] dark:border-[#302E29] px-6 py-6 space-y-5 shadow-soft-lg">
            <nav className="flex flex-col space-y-3 text-sm font-medium text-[#73736D] dark:text-[#A3A098]">
              <a href="#wardrobe" onClick={() => setMobileMenuOpen(false)} className="hover:text-[#222321] dark:hover:text-[#F2EFE9] py-1">
                Wardrobe
              </a>
              <a href="#features" onClick={() => setMobileMenuOpen(false)} className="hover:text-[#222321] dark:hover:text-[#F2EFE9] py-1">
                Features
              </a>
              <a href="#how-it-works" onClick={() => setMobileMenuOpen(false)} className="hover:text-[#222321] dark:hover:text-[#F2EFE9] py-1">
                How It Works
              </a>
              <a href="#occasions" onClick={() => setMobileMenuOpen(false)} className="hover:text-[#222321] dark:hover:text-[#F2EFE9] py-1">
                Occasions
              </a>
              <a href="#smart-shopping" onClick={() => setMobileMenuOpen(false)} className="hover:text-[#222321] dark:hover:text-[#F2EFE9] py-1">
                Gap Guide
              </a>
            </nav>

            <div className="pt-4 border-t border-[#DEDDD7] dark:border-[#302E29] flex flex-col gap-2.5">
              {isAuthenticated ? (
                <Button
                  variant="primary"
                  size="md"
                  onClick={() => {
                    setMobileMenuOpen(false);
                    navigate('/home');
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
                    className="w-full py-2.5 rounded-[3px] text-center text-xs font-semibold text-[#222321] dark:text-[#F2EFE9] border border-[#DEDDD7] dark:border-[#302E29]"
                  >
                    Sign In
                  </button>
                  <button
                    onClick={() => {
                      setMobileMenuOpen(false);
                      navigate('/signup');
                    }}
                    className="w-full py-2.5 rounded-[3px] text-center text-xs font-semibold bg-[#222321] text-[#F7F6F2] dark:bg-[#F2EFE9] dark:text-[#222321]"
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
              className="text-xs font-semibold tracking-wide text-[#626B54] dark:text-[#8C967B]"
            >
              The Intelligent Wardrobe
            </motion.p>

            <h1 className="font-serif text-[44px] sm:text-6xl xl:text-[72px] font-medium text-[#222321] dark:text-[#F2EFE9] tracking-[-0.02em] leading-[1.03]">
              <motion.span
                className="block"
                initial={shouldReduceMotion ? false : { opacity: 0, y: 18 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.55, delay: 0.05, ease: [0.16, 1, 0.3, 1] }}
              >
                Your wardrobe.
              </motion.span>
              <motion.span
                className="block italic font-normal text-[#713D46] dark:text-[#B3747D] mt-1"
                initial={shouldReduceMotion ? false : { opacity: 0, y: 18 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.55, delay: 0.14, ease: [0.16, 1, 0.3, 1] }}
              >
                A world of possibilities.
              </motion.span>
            </h1>

            <motion.p
              initial={shouldReduceMotion ? false : { opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5, delay: 0.22, ease: [0.16, 1, 0.3, 1] }}
              className="text-base sm:text-lg text-[#73736D] dark:text-[#A3A098] max-w-lg leading-relaxed"
            >
              Discover new ways to wear what you already own. Your wardrobe, thoughtfully styled around your calendar, occasions, and weather.
            </motion.p>

            <motion.div
              initial={shouldReduceMotion ? false : { opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5, delay: 0.28, ease: [0.16, 1, 0.3, 1] }}
              className="pt-1 flex flex-col sm:flex-row items-stretch sm:items-center gap-3.5"
            >
              <button
                onClick={() => navigate(isAuthenticated ? '/daily-fit' : '/signup')}
                className="inline-flex items-center justify-center gap-3 px-7 py-3.5 rounded-[3px] bg-[#222321] dark:bg-[#F2EFE9] text-[#F7F6F2] dark:text-[#222321] text-xs font-semibold hover:bg-[#626B54] dark:hover:bg-white transition-all duration-150 active:scale-[0.98] cursor-pointer group"
              >
                <span>{isAuthenticated ? 'See Today’s Outfit' : 'Get Started Free'}</span>
                <ArrowRight className="w-4 h-4 transition-transform duration-150 group-hover:translate-x-1" />
              </button>
              <button
                onClick={() => navigate(isAuthenticated ? '/wardrobe' : '/login')}
                className="inline-flex items-center justify-center px-7 py-3.5 rounded-[3px] border border-[#222321] dark:border-[#F2EFE9] text-[#222321] dark:text-[#F2EFE9] text-xs font-semibold hover:bg-[#EDEBE6] dark:hover:bg-[#24221F] transition-all duration-150 active:scale-[0.98] cursor-pointer"
              >
                {isAuthenticated ? 'Open Wardrobe' : 'Sign In'}
              </button>
            </motion.div>

            <div className="pt-7 border-t border-[#DEDDD7] dark:border-[#302E29] grid grid-cols-3 gap-6">
              <div>
                <p className="text-2xl font-serif font-medium text-[#222321] dark:text-[#F2EFE9]">100%</p>
                <p className="text-xs text-[#73736D] dark:text-[#A3A098] mt-0.5">
                  Your real owned clothes
                </p>
              </div>
              <div>
                <p className="text-2xl font-serif font-medium text-[#713D46] dark:text-[#B3747D]">7-Day</p>
                <p className="text-xs text-[#73736D] dark:text-[#A3A098] mt-0.5">
                  Non-repeating tops
                </p>
              </div>
              <div>
                <p className="text-2xl font-serif font-medium text-[#626B54] dark:text-[#8C967B]">Live</p>
                <p className="text-xs text-[#73736D] dark:text-[#A3A098] mt-0.5">
                  Weather &amp; calendar sync
                </p>
              </div>
            </div>
          </div>

          {/* Right Column: Editorial Lookbook Composition */}
          <div className="lg:col-span-6 relative mt-4 lg:mt-0">
            <div className="relative mx-auto max-w-lg lg:max-w-none lg:pl-8">
              <motion.div
                initial={shouldReduceMotion ? false : { opacity: 0, y: 20 }}
                animate={{
                  opacity: 1,
                  y: 0,
                  x: pointerOffset.x * -0.45,
                }}
                transition={{ duration: 0.65, ease: [0.16, 1, 0.3, 1] }}
                className="relative rounded-[4px] overflow-hidden border border-[#DEDDD7] dark:border-[#302E29] shadow-soft-xl aspect-[4/5] bg-[#EDEBE6] dark:bg-[#201E1B]"
              >
                <img
                  src="https://images.unsplash.com/photo-1539109136881-3be0616acf4b?auto=format&fit=crop&w=1000&q=85"
                  alt="Editorial outfit composition"
                  className="w-full h-full object-cover object-top"
                  loading="eager"
                  decoding="async"
                  fetchPriority="high"
                />
                <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-black/10 to-transparent" />
                <div className="absolute bottom-6 left-6 right-6 text-white space-y-1">
                  <span className="text-xs font-medium text-[#EDEBE6]/90 block">
                    Curated from your closet
                  </span>
                  <p className="text-2xl font-serif font-medium text-white">
                    Tailored Coat &amp; Silk Knit
                  </p>
                  <p className="text-xs text-white/80">Smart Casual · Matched to forecast &amp; schedule</p>
                </div>
              </motion.div>

              <motion.div
                initial={shouldReduceMotion ? false : { opacity: 0, y: 24 }}
                animate={{
                  opacity: 1,
                  y: pointerOffset.y * 0.6,
                  x: pointerOffset.x * 0.75,
                }}
                transition={{ duration: 0.65, delay: 0.12, ease: [0.16, 1, 0.3, 1] }}
                className="hidden sm:block absolute -bottom-8 -left-2 lg:left-0 w-44 md:w-52 rounded-[4px] overflow-hidden border border-[#DEDDD7] dark:border-[#302E29] shadow-soft-xl aspect-[4/5] bg-white dark:bg-[#201E1B]"
              >
                <img
                  src="https://images.unsplash.com/photo-1490481651871-ab68de25d43d?auto=format&fit=crop&w=600&q=80"
                  alt="Curated wardrobe staples"
                  className="w-full h-full object-cover"
                  loading="eager"
                  decoding="async"
                />
              </motion.div>
            </div>
          </div>
        </div>
      </section>

      {/* SECTION 2 — HOW IT WORKS */}
      <section id="how-it-works" className="border-t border-[#DEDDD7] dark:border-[#302E29] bg-[#FFFFFF] dark:bg-[#1C1B18] py-20 sm:py-28 transition-colors">
        <motion.div {...revealProps} className="max-w-7xl mx-auto px-6">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-16 items-center">
            <div className="lg:col-span-5 space-y-5">
              <p className="text-xs font-semibold text-[#626B54] dark:text-[#8C967B]">Philosophy</p>
              <h2 className="font-serif text-3xl sm:text-4xl lg:text-[42px] font-medium text-[#222321] dark:text-[#F2EFE9] leading-[1.12]">
                Start with what you{' '}
                <span className="italic font-normal text-[#713D46] dark:text-[#B3747D]">already own.</span>
              </h2>
              <p className="text-sm sm:text-base text-[#73736D] dark:text-[#A3A098] leading-relaxed">
                Most closets hold great pieces that go unworn. Upload photos once to build a searchable digital closet, unlock fresh outfit pairings, and save time every morning.
              </p>
            </div>

            <div className="lg:col-span-7 grid grid-cols-1 sm:grid-cols-2 gap-6">
              <div className="p-7 rounded-[4px] bg-[#F7F6F2] dark:bg-[#24221F] border border-[#DEDDD7] dark:border-[#302E29] space-y-2.5">
                <span className="font-serif text-2xl font-medium text-[#713D46] dark:text-[#B3747D]">Wear More</span>
                <h3 className="text-base font-semibold text-[#222321] dark:text-[#F2EFE9]">
                  Rotate Every Piece
                </h3>
                <p className="text-xs text-[#73736D] dark:text-[#A3A098] leading-relaxed">
                  Smart rotation keeps tops fresh day-to-day and prioritizes garments sitting untouched in your closet.
                </p>
              </div>

              <div className="p-7 rounded-[4px] bg-[#F7F6F2] dark:bg-[#24221F] border border-[#DEDDD7] dark:border-[#302E29] space-y-2.5">
                <span className="font-serif text-2xl font-medium text-[#626B54] dark:text-[#8C967B]">Zero Guesswork</span>
                <h3 className="text-base font-semibold text-[#222321] dark:text-[#F2EFE9]">
                  Ready Every Morning
                </h3>
                <p className="text-xs text-[#73736D] dark:text-[#A3A098] leading-relaxed">
                  Wake up to a complete outfit matched to your day&apos;s meetings, dress code, and local forecast.
                </p>
              </div>
            </div>
          </div>
        </motion.div>
      </section>

      {/* SECTION 3 — DIGITAL WARDROBE */}
      <section id="wardrobe" className="border-t border-[#DEDDD7] dark:border-[#302E29] bg-[#F7F6F2] dark:bg-[#171614] py-20 sm:py-28 transition-colors">
        <motion.div {...revealProps} className="max-w-7xl mx-auto px-6 space-y-12">
          <div className="max-w-2xl space-y-2.5">
            <p className="text-xs font-semibold text-[#626B54] dark:text-[#8C967B]">Digital Closet</p>
            <h2 className="font-serif text-3xl sm:text-4xl lg:text-[42px] font-medium text-[#222321] dark:text-[#F2EFE9] leading-[1.12]">
              Everything you own,{' '}
              <span className="italic font-normal text-[#713D46] dark:text-[#B3747D]">
                organized.
              </span>
            </h2>
            <p className="text-sm sm:text-base text-[#73736D] dark:text-[#A3A098] leading-relaxed">
              Tag pieces by category, color, season, and occasion in seconds.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-7">
            <div className="group space-y-4">
              <div className="aspect-[4/5] rounded-[4px] overflow-hidden border border-[#DEDDD7] dark:border-[#302E29] bg-[#EDEBE6] dark:bg-[#201E1B]">
                <img
                  src="https://images.unsplash.com/photo-1591047139829-d91aecb6caea?auto=format&fit=crop&w=700&q=80"
                  alt="Garment tagging"
                  loading="lazy"
                  decoding="async"
                  className="w-full h-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                />
              </div>
              <div className="space-y-1">
                <h3 className="font-serif text-2xl font-medium text-[#222321] dark:text-[#F2EFE9]">
                  Instant Garment Tagging
                </h3>
                <p className="text-xs text-[#73736D] dark:text-[#A3A098] leading-relaxed">
                  Detects category, color, pattern, and suitable occasions automatically from your photo.
                </p>
              </div>
            </div>

            <div className="group space-y-4">
              <div className="aspect-[4/5] rounded-[4px] overflow-hidden border border-[#DEDDD7] dark:border-[#302E29] bg-[#EDEBE6] dark:bg-[#201E1B]">
                <img
                  src="https://images.unsplash.com/photo-1445205170230-053b83016050?auto=format&fit=crop&w=700&q=80"
                  alt="Occasion Vault"
                  loading="lazy"
                  decoding="async"
                  className="w-full h-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                />
              </div>
              <div className="space-y-1">
                <h3 className="font-serif text-2xl font-medium text-[#222321] dark:text-[#F2EFE9]">
                  Occasion Vault
                </h3>
                <p className="text-xs text-[#73736D] dark:text-[#A3A098] leading-relaxed">
                  Reserve delicate silks, formalwear, and wedding pieces so everyday plans keep them protected.
                </p>
              </div>
            </div>

            <div className="group space-y-4">
              <div className="aspect-[4/5] rounded-[4px] overflow-hidden border border-[#DEDDD7] dark:border-[#302E29] bg-[#EDEBE6] dark:bg-[#201E1B]">
                <img
                  src="https://images.unsplash.com/photo-1549298916-b41d501d3772?auto=format&fit=crop&w=700&q=80"
                  alt="Wear and laundry tracking"
                  loading="lazy"
                  decoding="async"
                  className="w-full h-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                />
              </div>
              <div className="space-y-1">
                <h3 className="font-serif text-2xl font-medium text-[#222321] dark:text-[#F2EFE9]">
                  Wear &amp; Laundry Log
                </h3>
                <p className="text-xs text-[#73736D] dark:text-[#A3A098] leading-relaxed">
                  Log what you wore in one tap and automatically skip items currently in the wash.
                </p>
              </div>
            </div>
          </div>
        </motion.div>
      </section>

      {/* SECTION 4 — SMART STYLING */}
      <section id="features" className="border-t border-[#DEDDD7] dark:border-[#302E29] bg-[#FFFFFF] dark:bg-[#1C1B18] py-20 sm:py-28 transition-colors">
        <motion.div {...revealProps} className="max-w-7xl mx-auto px-6">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-16 items-center">
            <div className="lg:col-span-6 space-y-7">
              <div className="space-y-3">
                <p className="text-xs font-semibold text-[#626B54] dark:text-[#8C967B]">Daily &amp; Weekly Styling</p>
                <h2 className="font-serif text-3xl sm:text-4xl lg:text-[42px] font-medium text-[#222321] dark:text-[#F2EFE9] leading-[1.12]">
                  Built for real schedules{' '}
                  <span className="italic font-normal text-[#713D46] dark:text-[#B3747D]">
                    and real weather.
                  </span>
                </h2>
                <p className="text-sm sm:text-base text-[#73736D] dark:text-[#A3A098] leading-relaxed">
                  Every outfit balances color harmony, local temperature, and your calendar events using pieces from your own closet.
                </p>
              </div>

              <div className="space-y-4">
                <div className="flex items-start gap-3">
                  <div className="w-6 h-6 rounded-full bg-[#626B54]/12 text-[#626B54] dark:text-[#8C967B] flex items-center justify-center mt-0.5 shrink-0">
                    <Check className="w-3.5 h-3.5" />
                  </div>
                  <div>
                    <h4 className="text-sm font-semibold text-[#222321] dark:text-[#F2EFE9]">
                      Weather-Aware Layering
                    </h4>
                    <p className="text-xs text-[#73736D] dark:text-[#A3A098] mt-0.5">
                      Accounts for live temperature, wind, and rain before picking fabrics and outerwear.
                    </p>
                  </div>
                </div>

                <div className="flex items-start gap-3">
                  <div className="w-6 h-6 rounded-full bg-[#626B54]/12 text-[#626B54] dark:text-[#8C967B] flex items-center justify-center mt-0.5 shrink-0">
                    <Check className="w-3.5 h-3.5" />
                  </div>
                  <div>
                    <h4 className="text-sm font-semibold text-[#222321] dark:text-[#F2EFE9]">
                      Calendar &amp; Dress-Code Matching
                    </h4>
                    <p className="text-xs text-[#73736D] dark:text-[#A3A098] mt-0.5">
                      Reads your calendar events and weekly routine so Monday office meetings never look like weekend loungewear.
                    </p>
                  </div>
                </div>

                <div className="flex items-start gap-3">
                  <div className="w-6 h-6 rounded-full bg-[#626B54]/12 text-[#626B54] dark:text-[#8C967B] flex items-center justify-center mt-0.5 shrink-0">
                    <Check className="w-3.5 h-3.5" />
                  </div>
                  <div>
                    <h4 className="text-sm font-semibold text-[#222321] dark:text-[#F2EFE9]">
                      7-Day Non-Repeating Tops
                    </h4>
                    <p className="text-xs text-[#73736D] dark:text-[#A3A098] mt-0.5">
                      Plans all seven days together so shirts never repeat back-to-back across your week.
                    </p>
                  </div>
                </div>
              </div>
            </div>

            <div className="lg:col-span-6 bg-[#F7F6F2] dark:bg-[#24221F] border border-[#DEDDD7] dark:border-[#302E29] rounded-[4px] p-7">
              <div className="border-b border-[#DEDDD7] dark:border-[#302E29] pb-4 mb-5 flex items-center justify-between">
                <div>
                  <span className="text-xs font-medium text-[#626B54] dark:text-[#8C967B]">
                    Sample Breakdown
                  </span>
                  <p className="font-serif font-medium text-2xl text-[#222321] dark:text-[#F2EFE9]">
                    Smart Casual Look
                  </p>
                </div>
                <span className="px-3 py-1 bg-[#222321] dark:bg-[#F2EFE9] text-[#F7F6F2] dark:text-[#222321] text-xs font-semibold tabular-nums rounded-[2px]">
                  94% Match
                </span>
              </div>

              <div className="space-y-3">
                <div className="p-3.5 bg-white dark:bg-[#1C1B18] border border-[#DEDDD7] dark:border-[#302E29] rounded-[3px] flex items-center justify-between text-xs">
                  <span className="text-[#73736D] dark:text-[#A3A098]">Color Balance</span>
                  <span className="font-semibold text-[#222321] dark:text-[#F2EFE9]">
                    Navy &amp; Camel (92%)
                  </span>
                </div>
                <div className="p-3.5 bg-white dark:bg-[#1C1B18] border border-[#DEDDD7] dark:border-[#302E29] rounded-[3px] flex items-center justify-between text-xs">
                  <span className="text-[#73736D] dark:text-[#A3A098]">Weather Fit</span>
                  <span className="font-semibold text-[#222321] dark:text-[#F2EFE9]">
                    18°C · Breathable Cotton
                  </span>
                </div>
                <div className="p-3.5 bg-white dark:bg-[#1C1B18] border border-[#DEDDD7] dark:border-[#302E29] rounded-[3px] flex items-center justify-between text-xs">
                  <span className="text-[#73736D] dark:text-[#A3A098]">Occasion</span>
                  <span className="font-semibold text-[#222321] dark:text-[#F2EFE9]">
                    Workday · Smart Casual
                  </span>
                </div>
              </div>
            </div>
          </div>
        </motion.div>
      </section>

      {/* SECTION 5 — EVERY OCCASION */}
      <section id="occasions" className="border-t border-[#DEDDD7] dark:border-[#302E29] bg-[#F7F6F2] dark:bg-[#171614] py-20 sm:py-28 transition-colors">
        <motion.div {...revealProps} className="max-w-7xl mx-auto px-6 space-y-12">
          <div className="max-w-2xl space-y-2.5">
            <p className="text-xs font-semibold text-[#626B54] dark:text-[#8C967B]">Occasion Lookbook</p>
            <h2 className="font-serif text-3xl sm:text-4xl lg:text-[42px] font-medium text-[#222321] dark:text-[#F2EFE9] leading-[1.12]">
              Ready for{' '}
              <span className="italic font-normal text-[#713D46] dark:text-[#B3747D]">
                every occasion.
              </span>
            </h2>
            <p className="text-sm sm:text-base text-[#73736D] dark:text-[#A3A098] leading-relaxed">
              From daily commutes to formal celebrations, get outfits matched to the occasion.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-7">
            {occasionCards.map((card, idx) => (
              <div key={idx} className="group space-y-3.5">
                <div className="aspect-[4/5] rounded-[4px] overflow-hidden border border-[#DEDDD7] dark:border-[#302E29] bg-[#EDEBE6] dark:bg-[#201E1B] relative">
                  <img
                    src={card.image}
                    alt={card.title}
                    loading="lazy"
                    decoding="async"
                    className="w-full h-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                  />
                  <div className="absolute top-3 left-3 bg-[#222321]/75 backdrop-blur-xs text-[#F7F6F2] text-[11px] font-medium px-2.5 py-1 rounded-[2px]">
                    {card.tag}
                  </div>
                </div>
                <div className="space-y-1">
                  <div className="flex items-baseline justify-between gap-2">
                    <h3 className="font-serif text-2xl font-medium text-[#222321] dark:text-[#F2EFE9]">
                      {card.title}
                    </h3>
                    <span className="text-xs font-medium text-[#713D46] dark:text-[#B3747D] shrink-0">
                      {card.subtitle}
                    </span>
                  </div>
                  <p className="text-xs text-[#73736D] dark:text-[#A3A098] leading-relaxed">
                    {card.description}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </motion.div>
      </section>

      {/* SECTION 6 — SMARTER SHOPPING */}
      <section id="smart-shopping" className="border-t border-[#DEDDD7] dark:border-[#302E29] bg-[#FFFFFF] dark:bg-[#1C1B18] py-20 sm:py-28 transition-colors">
        <motion.div {...revealProps} className="max-w-7xl mx-auto px-6">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-16 items-center">
            <div className="lg:col-span-6 space-y-6">
              <p className="text-xs font-semibold text-[#626B54] dark:text-[#8C967B]">Wardrobe Gap Guide</p>
              <h2 className="font-serif text-3xl sm:text-4xl lg:text-[42px] font-medium text-[#222321] dark:text-[#F2EFE9] leading-[1.12]">
                Spot wardrobe gaps{' '}
                <span className="italic font-normal text-[#713D46] dark:text-[#B3747D]">
                  before you shop.
                </span>
              </h2>
              <p className="text-sm sm:text-base text-[#73736D] dark:text-[#A3A098] leading-relaxed">
                See which missing basics unlock the most new outfits with clothes you already have.
              </p>
              <div className="space-y-3 pt-1">
                <div className="p-4 bg-[#F7F6F2] dark:bg-[#24221F] border border-[#DEDDD7] dark:border-[#302E29] rounded-[4px]">
                  <h4 className="text-xs font-semibold text-[#222321] dark:text-[#F2EFE9]">
                    Wardrobe Gap Analysis
                  </h4>
                  <p className="text-xs text-[#73736D] dark:text-[#A3A098] mt-1">
                    Finds missing foundation garments that multiply your current outfit combinations.
                  </p>
                </div>
                <div className="p-4 bg-[#F7F6F2] dark:bg-[#24221F] border border-[#DEDDD7] dark:border-[#302E29] rounded-[4px]">
                  <h4 className="text-xs font-semibold text-[#222321] dark:text-[#F2EFE9]">
                    Outfit Compatibility Check
                  </h4>
                  <p className="text-xs text-[#73736D] dark:text-[#A3A098] mt-1">
                    Ask your wardrobe assistant how a prospective piece pairs with what you already own.
                  </p>
                </div>
              </div>
            </div>

            <div className="lg:col-span-6 relative">
              <div className="rounded-[4px] overflow-hidden border border-[#DEDDD7] dark:border-[#302E29] shadow-soft-lg aspect-[16/10] bg-[#EDEBE6] dark:bg-[#201E1B]">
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
      <section className="border-t border-[#DEDDD7] dark:border-[#302E29] bg-[#EDEBE6]/65 dark:bg-[#171614] py-20 sm:py-28 text-center transition-colors">
        <motion.div {...revealProps} className="max-w-3xl mx-auto px-6 space-y-6">
          <h2 className="font-serif text-4xl sm:text-5xl font-medium text-[#222321] dark:text-[#F2EFE9] leading-[1.08]">
            Ready to simplify{' '}
            <span className="italic font-normal text-[#713D46] dark:text-[#B3747D]">
              getting dressed?
            </span>
          </h2>
          <p className="text-sm sm:text-base text-[#73736D] dark:text-[#A3A098] max-w-lg mx-auto leading-relaxed">
            Create your digital wardrobe in minutes and get personalized outfits every day.
          </p>

          <div className="pt-2 flex flex-col sm:flex-row items-center justify-center gap-3.5">
            <button
              onClick={() => navigate(isAuthenticated ? '/home' : '/signup')}
              className="inline-flex items-center justify-center gap-3 px-8 py-3.5 rounded-[3px] bg-[#222321] dark:bg-[#F2EFE9] text-[#F7F6F2] dark:text-[#222321] text-xs font-semibold hover:bg-[#626B54] dark:hover:bg-white transition-all duration-150 active:scale-[0.98] cursor-pointer group"
            >
              <span>{isAuthenticated ? 'Open TailorBird' : 'Create Free Account'}</span>
              <ArrowRight className="w-4 h-4 transition-transform duration-150 group-hover:translate-x-1" />
            </button>
            {!isAuthenticated && (
              <button
                onClick={() => navigate('/login')}
                className="inline-flex items-center justify-center px-8 py-3.5 rounded-[3px] border border-[#222321] dark:border-[#F2EFE9] text-[#222321] dark:text-[#F2EFE9] text-xs font-semibold hover:bg-[#FFFFFF] dark:hover:bg-[#24221F] transition-all duration-150 active:scale-[0.98] cursor-pointer"
              >
                Sign In
              </button>
            )}
          </div>
        </motion.div>
      </section>

      {/* FOOTER */}
      <footer className="border-t border-[#DEDDD7] dark:border-[#302E29] py-12 bg-[#FFFFFF] dark:bg-[#171614] text-xs text-[#73736D] dark:text-[#A3A098] transition-colors">
        <div className="max-w-7xl mx-auto px-6 space-y-8">
          <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-6 pb-6 border-b border-[#DEDDD7] dark:border-[#302E29]">
            <TailorBirdLogo size="sm" onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })} />
            <p className="text-xs text-[#73736D] dark:text-[#A3A098] max-w-md">
              Personal wardrobe organizer, daily outfit planner, and weekly rotation assistant.
            </p>
          </div>

          <div className="flex flex-col sm:flex-row items-center justify-between gap-4 text-xs">
            <span>&copy; {new Date().getFullYear()} TailorBird. All rights reserved.</span>
            <div className="flex items-center gap-6">
              <a href="#wardrobe" className="hover:text-[#222321] dark:hover:text-[#F2EFE9]">Wardrobe</a>
              <a href="#features" className="hover:text-[#222321] dark:hover:text-[#F2EFE9]">Features</a>
              <a href="#occasions" className="hover:text-[#222321] dark:hover:text-[#F2EFE9]">Occasions</a>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
};
