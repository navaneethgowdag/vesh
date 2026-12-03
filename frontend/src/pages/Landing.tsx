import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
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

  const occasionCards = [
    {
      title: 'Executive & Office',
      subtitle: 'Boardroom Polish',
      formality: 'High Formality · 0.75',
      image: 'https://images.unsplash.com/photo-1507679799987-c73779587ccf?auto=format&fit=crop&w=800&q=85',
      description: 'Structured silhouettes, restrained palettes, and tailored balance designed for leadership and presence.',
      tag: 'Office · Presentation',
    },
    {
      title: 'Casual Outing',
      subtitle: 'Effortless Ease',
      formality: 'Balanced Formality · 0.40',
      image: 'https://images.unsplash.com/photo-1490481651871-ab68de25d43d?auto=format&fit=crop&w=800&q=85',
      description: 'Relaxed trousers, artisanal knitwear, and thoughtful layers made for cafe catch-ups and gallery strolls.',
      tag: 'Daytime · Weekend',
    },
    {
      title: 'Global Travel',
      subtitle: 'Transit & Motion',
      formality: 'Versatile Comfort · 0.35',
      image: 'https://images.unsplash.com/photo-1485230895905-ec40ba36b9bc?auto=format&fit=crop&w=800&q=85',
      description: 'Wrinkle-resilient textiles, modular temperature layering, and comfortable closed footwear ready for any timezone.',
      tag: 'Airport · Exploration',
    },
    {
      title: 'Ceremonial & Wedding',
      subtitle: 'Heritage Elegance',
      formality: 'Celebratory · 0.90',
      image: 'https://images.unsplash.com/photo-1610030469983-98e550d6193c?auto=format&fit=crop&w=800&q=85',
      description: 'Rich handlooms, regal sherwanis, and handcrafted sarees honoring deep ceremonial heritage.',
      tag: 'Weddings · Festivals',
    },
    {
      title: 'Evening Gala & Party',
      subtitle: 'Nocturne Glamour',
      formality: 'Elevated Drama · 0.85',
      image: 'https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?auto=format&fit=crop&w=800&q=85',
      description: 'Architectural cuts, deep jewel tones, and statement outerwear curated for nightfall celebrations.',
      tag: 'Cocktail · Gala',
    },
  ];

  return (
    <div className="min-h-screen bg-[#F3EEE8] dark:bg-[#1A151C] text-[#29202B] dark:text-[#F3EEE8] font-sans transition-colors duration-200">
      {/* ------------------------------------------------------------- */}
      {/* MINIMAL HORIZONTAL NAVIGATION BAR                            */}
      {/* ------------------------------------------------------------- */}
      <header className="sticky top-0 z-50 bg-[#F3EEE8]/90 dark:bg-[#1A151C]/90 backdrop-blur-md border-b border-[#DCD4CC] dark:border-[#392F3E]">
        <div className="max-w-7xl mx-auto px-6 h-20 flex items-center justify-between">
          {/* Left Navigation Links (Desktop) */}
          <nav className="hidden lg:flex items-center gap-8 text-[11px] font-sans font-medium uppercase tracking-[0.2em] text-[#6D7068] dark:text-[#A89E9B]">
            <a href="#wardrobe" className="hover:text-[#29202B] dark:hover:text-[#F3EEE8] transition-colors">
              Wardrobe
            </a>
            <a href="#features" className="hover:text-[#29202B] dark:hover:text-[#F3EEE8] transition-colors">
              Features
            </a>
            <a href="#how-it-works" className="hover:text-[#29202B] dark:hover:text-[#F3EEE8] transition-colors">
              How It Works
            </a>
          </nav>

          {/* Centered Brand Logo (Desktop) */}
          <TailorBirdLogo
            size="md"
            onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
          />

          {/* Right Navigation & Auth Actions */}
          <div className="hidden lg:flex items-center gap-8">
            <nav className="flex items-center gap-8 text-[11px] font-sans font-medium uppercase tracking-[0.2em] text-[#6D7068] dark:text-[#A89E9B]">
              <a href="#occasions" className="hover:text-[#29202B] dark:hover:text-[#F3EEE8] transition-colors">
                Occasions
              </a>
              <a href="#smart-shopping" className="hover:text-[#29202B] dark:hover:text-[#F3EEE8] transition-colors">
                Gap Guide
              </a>
            </nav>

            <div className="h-4 w-[1px] bg-[#DCD4CC] dark:bg-[#392F3E]" />

            <div className="flex items-center gap-4">
              {isAuthenticated ? (
                <button
                  onClick={() => navigate('/home')}
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-[2px] bg-[#29202B] dark:bg-[#F3EEE8] text-[#FFFFFF] dark:text-[#29202B] text-xs font-sans font-semibold uppercase tracking-[0.16em] hover:bg-[#743C49] dark:hover:bg-[#FFFFFF] transition-colors cursor-pointer shadow-xs"
                >
                  <span>Open App</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              ) : (
                <>
                  <button
                    onClick={() => navigate('/login')}
                    className="text-xs font-sans font-semibold uppercase tracking-[0.16em] text-[#29202B] dark:text-[#F3EEE8] hover:text-[#743C49] dark:hover:text-[#D5A6A0] transition-colors px-2 py-1 cursor-pointer"
                  >
                    Sign In
                  </button>
                  <button
                    onClick={() => navigate('/signup')}
                    className="inline-flex items-center px-5 py-2.5 rounded-[2px] border border-[#29202B] dark:border-[#F3EEE8] text-[#29202B] dark:text-[#F3EEE8] text-xs font-sans font-semibold uppercase tracking-[0.16em] hover:bg-[#29202B] hover:text-[#FFFFFF] dark:hover:bg-[#F3EEE8] dark:hover:text-[#29202B] transition-all cursor-pointer shadow-xs"
                  >
                    Get Started
                  </button>
                </>
              )}
            </div>
          </div>

          {/* Mobile Menu Toggle Button */}
          <div className="flex lg:hidden items-center gap-2">
            <button
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              className="p-2 rounded-[2px] text-[#29202B] dark:text-[#F3EEE8] hover:bg-black/5 dark:hover:bg-white/5 transition-colors cursor-pointer"
              aria-label="Toggle navigation menu"
            >
              {mobileMenuOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
            </button>
          </div>
        </div>

        {/* Mobile Navigation Drawer */}
        {mobileMenuOpen && (
          <div className="lg:hidden bg-[#FFFFFF] dark:bg-[#1A151C] border-b border-[#DCD4CC] dark:border-[#392F3E] px-6 py-6 space-y-6 shadow-xl animate-in slide-in-from-top-2">
            <nav className="flex flex-col space-y-4 text-xs font-sans font-semibold uppercase tracking-[0.2em] text-[#6D7068] dark:text-[#A89E9B]">
              <a
                href="#wardrobe"
                onClick={() => setMobileMenuOpen(false)}
                className="hover:text-[#29202B] dark:hover:text-[#F3EEE8] transition-colors py-1"
              >
                Wardrobe
              </a>
              <a
                href="#features"
                onClick={() => setMobileMenuOpen(false)}
                className="hover:text-[#29202B] dark:hover:text-[#F3EEE8] transition-colors py-1"
              >
                Features
              </a>
              <a
                href="#how-it-works"
                onClick={() => setMobileMenuOpen(false)}
                className="hover:text-[#29202B] dark:hover:text-[#F3EEE8] transition-colors py-1"
              >
                How It Works
              </a>
              <a
                href="#occasions"
                onClick={() => setMobileMenuOpen(false)}
                className="hover:text-[#29202B] dark:hover:text-[#F3EEE8] transition-colors py-1"
              >
                Occasions
              </a>
              <a
                href="#smart-shopping"
                onClick={() => setMobileMenuOpen(false)}
                className="hover:text-[#29202B] dark:hover:text-[#F3EEE8] transition-colors py-1"
              >
                Gap Guide
              </a>
            </nav>

            <div className="pt-4 border-t border-[#DCD4CC] dark:border-[#392F3E] flex flex-col gap-3">
              {isAuthenticated ? (
                <Button
                  variant="primary"
                  size="md"
                  onClick={() => {
                    setMobileMenuOpen(false);
                    navigate('/home');
                  }}
                  className="w-full uppercase tracking-[0.16em] text-xs"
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
                    className="w-full py-2.5 rounded-[2px] text-center text-xs font-sans font-semibold uppercase tracking-[0.16em] text-[#29202B] dark:text-[#F3EEE8] border border-[#DCD4CC] dark:border-[#392F3E]"
                  >
                    Sign In
                  </button>
                  <button
                    onClick={() => {
                      setMobileMenuOpen(false);
                      navigate('/signup');
                    }}
                    className="w-full py-2.5 rounded-[2px] text-center text-xs font-sans font-semibold uppercase tracking-[0.16em] bg-[#29202B] text-white dark:bg-[#F3EEE8] dark:text-[#29202B]"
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
      <section className="relative max-w-7xl mx-auto px-6 pt-14 sm:pt-20 lg:pt-24 pb-20 sm:pb-28 overflow-hidden">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-16 items-center">
          {/* Asymmetric Left Column: Typography & CTAs */}
          <div className="lg:col-span-7 space-y-7 lg:pr-6">
            <h1 className="text-4xl sm:text-5xl md:text-6xl xl:text-[68px] font-sans font-extrabold text-[#29202B] dark:text-[#F3EEE8] tracking-tight leading-[1.06]">
              <span className="block">Your Wardrobe.</span>
              <span className="block text-[#743C49] dark:text-[#D5A6A0] my-1">
                Styled Daily.
              </span>
              <span className="block">Zero Repeats.</span>
            </h1>

            <p className="text-base sm:text-lg text-[#6D7068] dark:text-[#A89E9B] max-w-xl font-normal leading-relaxed font-sans">
              Organize the clothes you already own and get complete daily and 7-day outfit plans matched to your calendar, occasion, and weather.
            </p>

            {/* Primary & Secondary CTAs */}
            <div className="pt-1 flex flex-col sm:flex-row items-stretch sm:items-center gap-3.5">
              <button
                onClick={() => navigate(isAuthenticated ? '/daily-fit' : '/signup')}
                className="inline-flex items-center justify-center gap-3 px-7 py-3.5 rounded-[3px] bg-[#29202B] dark:bg-[#F3EEE8] text-[#FFFFFF] dark:text-[#29202B] text-xs font-sans font-semibold uppercase tracking-[0.16em] hover:bg-[#743C49] dark:hover:bg-[#FFFFFF] transition-all duration-200 shadow-sm cursor-pointer group"
              >
                <span>{isAuthenticated ? 'See Today’s Outfit' : 'Get Started Free'}</span>
                <ArrowRight className="w-4 h-4 transition-transform group-hover:translate-x-1" />
              </button>
              <button
                onClick={() => navigate(isAuthenticated ? '/wardrobe' : '/login')}
                className="inline-flex items-center justify-center px-7 py-3.5 rounded-[3px] border border-[#29202B] dark:border-[#F3EEE8] text-[#29202B] dark:text-[#F3EEE8] text-xs font-sans font-semibold uppercase tracking-[0.16em] hover:bg-[#29202B] hover:text-[#FFFFFF] dark:hover:bg-[#F3EEE8] dark:hover:text-[#29202B] transition-all duration-200 cursor-pointer shadow-2xs"
              >
                {isAuthenticated ? 'Open Wardrobe' : 'Sign In'}
              </button>
            </div>

            {/* Concise Feature Highlights */}
            <div className="pt-7 border-t border-[#DCD4CC] dark:border-[#392F3E] grid grid-cols-3 gap-6">
              <div>
                <p className="text-xl sm:text-2xl font-sans font-extrabold text-[#29202B] dark:text-[#F3EEE8]">100%</p>
                <p className="text-[11px] font-sans font-medium text-[#6D7068] dark:text-[#A89E9B] mt-0.5">
                  Your real owned clothes
                </p>
              </div>
              <div>
                <p className="text-xl sm:text-2xl font-sans font-extrabold text-[#743C49] dark:text-[#D5A6A0]">7-Day</p>
                <p className="text-[11px] font-sans font-medium text-[#6D7068] dark:text-[#A89E9B] mt-0.5">
                  Shirt-unique rotation
                </p>
              </div>
              <div>
                <p className="text-xl sm:text-2xl font-sans font-extrabold text-[#29202B] dark:text-[#F3EEE8]">Live</p>
                <p className="text-[11px] font-sans font-medium text-[#6D7068] dark:text-[#A89E9B] mt-0.5">
                  Weather & calendar sync
                </p>
              </div>
            </div>
          </div>

          {/* Right Column: Hero Photo */}
          <div className="lg:col-span-5 relative mt-4 lg:mt-0">
            <div className="relative mx-auto max-w-md lg:max-w-none">
              <div className="relative rounded-[4px] overflow-hidden border border-[#DCD4CC] dark:border-[#392F3E] shadow-xl aspect-[3/4] bg-[#29202B]">
                <img
                  src="https://images.unsplash.com/photo-1539109136881-3be0616acf4b?auto=format&fit=crop&w=1000&q=80"
                  alt="Wardrobe outfit pairing"
                  className="w-full h-full object-cover object-top"
                  loading="eager"
                  decoding="async"
                  fetchPriority="high"
                />
                <div className="absolute inset-0 bg-gradient-to-t from-black/75 via-black/15 to-transparent" />
                <div className="absolute bottom-6 left-6 right-6 text-white space-y-1">
                  <span className="text-[10px] font-sans font-bold uppercase tracking-[0.2em] text-[#D5A6A0] block">
                    Today’s Pick
                  </span>
                  <p className="text-xl font-sans font-bold text-[#F3EEE8]">
                    Tailored Coat &amp; Silk Knit
                  </p>
                  <p className="text-xs font-sans text-white/75">Smart Casual · 18°C Clear</p>
                </div>
              </div>

              <div className="hidden sm:block absolute -bottom-8 -left-8 w-44 rounded-[4px] overflow-hidden border border-[#DCD4CC] dark:border-[#392F3E] shadow-2xl aspect-[4/5] bg-white dark:bg-[#241D27]">
                <img
                  src="https://images.unsplash.com/photo-1490481651871-ab68de25d43d?auto=format&fit=crop&w=500&q=80"
                  alt="Wardrobe essentials"
                  className="w-full h-full object-cover"
                  loading="lazy"
                  decoding="async"
                />
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* SECTION 2 — HOW IT WORKS */}
      <section id="how-it-works" className="border-t border-[#DCD4CC] dark:border-[#392F3E] bg-[#FFFFFF] dark:bg-[#201824] py-20 sm:py-28 transition-colors">
        <div className="max-w-7xl mx-auto px-6">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-16 items-center">
            <div className="lg:col-span-5 space-y-5">
              <h2 className="text-3xl sm:text-4xl font-sans font-extrabold text-[#29202B] dark:text-[#F3EEE8] tracking-tight leading-tight">
                Start with what you{' '}
                <span className="text-[#743C49] dark:text-[#D5A6A0]">already own.</span>
              </h2>
              <p className="text-sm sm:text-base text-[#6D7068] dark:text-[#A89E9B] leading-relaxed font-sans">
                Most closets hold great pieces that go unworn. Upload photos once to build a searchable digital closet, unlock fresh outfit pairings, and save time every morning.
              </p>
            </div>

            <div className="lg:col-span-7 grid grid-cols-1 sm:grid-cols-2 gap-6">
              <div className="p-7 rounded-[4px] bg-[#FAF6F0] dark:bg-[#1A151C] border border-[#DCD4CC] dark:border-[#392F3E] space-y-2.5">
                <span className="text-2xl font-sans font-extrabold text-[#743C49] dark:text-[#D5A6A0]">Wear More</span>
                <h3 className="text-base font-sans font-bold text-[#29202B] dark:text-[#F3EEE8]">
                  Rotate Every Piece
                </h3>
                <p className="text-xs text-[#6D7068] dark:text-[#A89E9B] leading-relaxed font-sans">
                  Smart rotation keeps tops fresh day-to-day and prioritizes garments sitting untouched in your closet.
                </p>
              </div>

              <div className="p-7 rounded-[4px] bg-[#FAF6F0] dark:bg-[#1A151C] border border-[#DCD4CC] dark:border-[#392F3E] space-y-2.5">
                <span className="text-2xl font-sans font-extrabold text-[#29202B] dark:text-[#F3EEE8]">Zero Guesswork</span>
                <h3 className="text-base font-sans font-bold text-[#29202B] dark:text-[#F3EEE8]">
                  Ready Every Morning
                </h3>
                <p className="text-xs text-[#6D7068] dark:text-[#A89E9B] leading-relaxed font-sans">
                  Wake up to a complete outfit matched to your day&apos;s meetings, dress code, and local forecast.
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* SECTION 3 — DIGITAL WARDROBE */}
      <section id="wardrobe" className="border-t border-[#DCD4CC] dark:border-[#392F3E] bg-[#F3EEE8] dark:bg-[#1A151C] py-20 sm:py-28 transition-colors">
        <div className="max-w-7xl mx-auto px-6 space-y-12">
          <div className="max-w-2xl space-y-2.5">
            <h2 className="text-3xl sm:text-4xl font-sans font-extrabold text-[#29202B] dark:text-[#F3EEE8] tracking-tight">
              Everything you own,{' '}
              <span className="text-[#743C49] dark:text-[#D5A6A0]">
                organized.
              </span>
            </h2>
            <p className="text-sm sm:text-base text-[#6D7068] dark:text-[#A89E9B] font-sans leading-relaxed">
              Tag pieces by category, color, season, and occasion in seconds.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            <div className="bg-white dark:bg-[#241D27] border border-[#DCD4CC] dark:border-[#392F3E] rounded-[4px] overflow-hidden group shadow-xs">
              <div className="aspect-[4/5] overflow-hidden bg-[#FAF6F0] dark:bg-[#1A151C]">
                <img
                  src="https://images.unsplash.com/photo-1591047139829-d91aecb6caea?auto=format&fit=crop&w=700&q=80"
                  alt="Garment tagging"
                  loading="lazy"
                  decoding="async"
                  className="w-full h-full object-cover transition-transform duration-500 group-hover:scale-105"
                />
              </div>
              <div className="p-6 space-y-1.5">
                <h3 className="font-sans text-lg font-bold text-[#29202B] dark:text-[#F3EEE8]">
                  Instant Garment Tagging
                </h3>
                <p className="text-xs text-[#6D7068] dark:text-[#A89E9B] font-sans leading-relaxed">
                  Detects category, color, pattern, and suitable occasions automatically from your photo.
                </p>
              </div>
            </div>

            <div className="bg-white dark:bg-[#241D27] border border-[#DCD4CC] dark:border-[#392F3E] rounded-[4px] overflow-hidden group shadow-xs">
              <div className="aspect-[4/5] overflow-hidden bg-[#FAF6F0] dark:bg-[#1A151C]">
                <img
                  src="https://images.unsplash.com/photo-1445205170230-053b83016050?auto=format&fit=crop&w=700&q=80"
                  alt="Occasion Vault"
                  loading="lazy"
                  decoding="async"
                  className="w-full h-full object-cover transition-transform duration-500 group-hover:scale-105"
                />
              </div>
              <div className="p-6 space-y-1.5">
                <h3 className="font-sans text-lg font-bold text-[#29202B] dark:text-[#F3EEE8]">
                  Occasion Vault
                </h3>
                <p className="text-xs text-[#6D7068] dark:text-[#A89E9B] font-sans leading-relaxed">
                  Reserve delicate silks, formalwear, and wedding pieces so everyday plans keep them protected.
                </p>
              </div>
            </div>

            <div className="bg-white dark:bg-[#241D27] border border-[#DCD4CC] dark:border-[#392F3E] rounded-[4px] overflow-hidden group shadow-xs">
              <div className="aspect-[4/5] overflow-hidden bg-[#FAF6F0] dark:bg-[#1A151C]">
                <img
                  src="https://images.unsplash.com/photo-1549298916-b41d501d3772?auto=format&fit=crop&w=700&q=80"
                  alt="Wear and laundry tracking"
                  loading="lazy"
                  decoding="async"
                  className="w-full h-full object-cover transition-transform duration-500 group-hover:scale-105"
                />
              </div>
              <div className="p-6 space-y-1.5">
                <h3 className="font-sans text-lg font-bold text-[#29202B] dark:text-[#F3EEE8]">
                  Wear &amp; Laundry Log
                </h3>
                <p className="text-xs text-[#6D7068] dark:text-[#A89E9B] font-sans leading-relaxed">
                  Log what you wore in one tap and automatically skip items currently in the wash.
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* SECTION 4 — SMART STYLING */}
      <section id="features" className="border-t border-[#DCD4CC] dark:border-[#392F3E] bg-[#FFFFFF] dark:bg-[#201824] py-20 sm:py-28 transition-colors">
        <div className="max-w-7xl mx-auto px-6">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-16 items-center">
            <div className="lg:col-span-6 space-y-7">
              <div className="space-y-3">
                <h2 className="text-3xl sm:text-4xl font-sans font-extrabold text-[#29202B] dark:text-[#F3EEE8] tracking-tight leading-tight">
                  Built for real schedules{' '}
                  <span className="text-[#743C49] dark:text-[#D5A6A0]">
                    and real weather.
                  </span>
                </h2>
                <p className="text-sm sm:text-base text-[#6D7068] dark:text-[#A89E9B] font-sans leading-relaxed">
                  Every outfit balances color harmony, local temperature, and your calendar events using pieces from your own closet.
                </p>
              </div>

              <div className="space-y-4">
                <div className="flex items-start gap-3">
                  <div className="w-6 h-6 rounded-full bg-[#743C49]/10 text-[#743C49] dark:text-[#D5A6A0] flex items-center justify-center mt-0.5 shrink-0">
                    <Check className="w-3.5 h-3.5" />
                  </div>
                  <div>
                    <h4 className="text-sm font-bold text-[#29202B] dark:text-[#F3EEE8]">
                      Weather-Aware Layering
                    </h4>
                    <p className="text-xs text-[#6D7068] dark:text-[#A89E9B] mt-0.5 font-sans">
                      Accounts for live temperature, wind, and rain before picking fabrics and outerwear.
                    </p>
                  </div>
                </div>

                <div className="flex items-start gap-3">
                  <div className="w-6 h-6 rounded-full bg-[#743C49]/10 text-[#743C49] dark:text-[#D5A6A0] flex items-center justify-center mt-0.5 shrink-0">
                    <Check className="w-3.5 h-3.5" />
                  </div>
                  <div>
                    <h4 className="text-sm font-bold text-[#29202B] dark:text-[#F3EEE8]">
                      Calendar &amp; Dress-Code Matching
                    </h4>
                    <p className="text-xs text-[#6D7068] dark:text-[#A89E9B] mt-0.5 font-sans">
                      Reads your calendar events and weekly routine so Monday office meetings never look like weekend loungewear.
                    </p>
                  </div>
                </div>

                <div className="flex items-start gap-3">
                  <div className="w-6 h-6 rounded-full bg-[#743C49]/10 text-[#743C49] dark:text-[#D5A6A0] flex items-center justify-center mt-0.5 shrink-0">
                    <Check className="w-3.5 h-3.5" />
                  </div>
                  <div>
                    <h4 className="text-sm font-bold text-[#29202B] dark:text-[#F3EEE8]">
                      7-Day Non-Repeating Tops
                    </h4>
                    <p className="text-xs text-[#6D7068] dark:text-[#A89E9B] mt-0.5 font-sans">
                      Plans all seven days together so shirts never repeat back-to-back across your week.
                    </p>
                  </div>
                </div>
              </div>
            </div>

            <div className="lg:col-span-6 bg-[#FAF6F0] dark:bg-[#1A151C] border border-[#DCD4CC] dark:border-[#392F3E] rounded-[4px] p-7 shadow-sm">
              <div className="border-b border-[#DCD4CC] dark:border-[#392F3E] pb-4 mb-5 flex items-center justify-between">
                <div>
                  <span className="text-[10px] font-mono uppercase tracking-[0.16em] text-[#743C49] dark:text-[#D5A6A0]">
                    Sample Breakdown
                  </span>
                  <p className="font-sans font-bold text-lg text-[#29202B] dark:text-[#F3EEE8]">
                    Smart Casual Look
                  </p>
                </div>
                <span className="px-3 py-1 bg-[#29202B] dark:bg-[#F3EEE8] text-white dark:text-[#29202B] font-mono text-xs rounded-[2px]">
                  94% Match
                </span>
              </div>

              <div className="space-y-3.5">
                <div className="p-3.5 bg-white dark:bg-[#241D27] border border-[#DCD4CC] dark:border-[#392F3E] rounded-[3px] flex items-center justify-between text-xs">
                  <span className="text-[#6D7068] dark:text-[#A89E9B]">Color Balance</span>
                  <span className="font-mono font-semibold text-[#29202B] dark:text-[#F3EEE8]">
                    Navy &amp; Camel (92%)
                  </span>
                </div>
                <div className="p-3.5 bg-white dark:bg-[#241D27] border border-[#DCD4CC] dark:border-[#392F3E] rounded-[3px] flex items-center justify-between text-xs">
                  <span className="text-[#6D7068] dark:text-[#A89E9B]">Weather Fit</span>
                  <span className="font-mono font-semibold text-[#29202B] dark:text-[#F3EEE8]">
                    18°C · Breathable Cotton
                  </span>
                </div>
                <div className="p-3.5 bg-white dark:bg-[#241D27] border border-[#DCD4CC] dark:border-[#392F3E] rounded-[3px] flex items-center justify-between text-xs">
                  <span className="text-[#6D7068] dark:text-[#A89E9B]">Occasion</span>
                  <span className="font-mono font-semibold text-[#29202B] dark:text-[#F3EEE8]">
                    Workday · Smart Casual
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* SECTION 5 — EVERY OCCASION */}
      <section id="occasions" className="border-t border-[#DCD4CC] dark:border-[#392F3E] bg-[#F3EEE8] dark:bg-[#1A151C] py-20 sm:py-28 transition-colors">
        <div className="max-w-7xl mx-auto px-6 space-y-12">
          <div className="max-w-2xl space-y-2.5">
            <h2 className="text-3xl sm:text-4xl font-sans font-extrabold text-[#29202B] dark:text-[#F3EEE8] tracking-tight">
              Ready for{' '}
              <span className="text-[#743C49] dark:text-[#D5A6A0]">
                every occasion.
              </span>
            </h2>
            <p className="text-sm sm:text-base text-[#6D7068] dark:text-[#A89E9B] font-sans leading-relaxed">
              From daily commutes to formal celebrations, get outfits matched to the occasion.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {occasionCards.map((card, idx) => (
              <div
                key={idx}
                className="bg-white dark:bg-[#241D27] border border-[#DCD4CC] dark:border-[#392F3E] rounded-[4px] overflow-hidden group hover:border-[#743C49] dark:hover:border-[#D5A6A0] transition-all shadow-xs"
              >
                <div className="aspect-[4/5] overflow-hidden bg-[#29202B] relative">
                  <img
                    src={card.image}
                    alt={card.title}
                    loading="lazy"
                    decoding="async"
                    className="w-full h-full object-cover transition-transform duration-500 group-hover:scale-105"
                  />
                  <div className="absolute top-3 left-3 bg-black/60 backdrop-blur-xs text-white text-[10px] font-mono px-2 py-0.5 rounded-[2px] uppercase tracking-wider">
                    {card.tag}
                  </div>
                </div>
                <div className="p-6 space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="font-sans text-lg font-bold text-[#29202B] dark:text-[#F3EEE8]">
                      {card.title}
                    </h3>
                    <span className="text-[11px] font-sans font-semibold text-[#743C49] dark:text-[#D5A6A0] shrink-0">
                      {card.subtitle}
                    </span>
                  </div>
                  <p className="text-xs text-[#6D7068] dark:text-[#A89E9B] font-sans leading-relaxed">
                    {card.description}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* SECTION 6 — SMARTER SHOPPING */}
      <section id="smart-shopping" className="border-t border-[#DCD4CC] dark:border-[#392F3E] bg-[#FFFFFF] dark:bg-[#201824] py-20 sm:py-28 transition-colors">
        <div className="max-w-7xl mx-auto px-6">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-16 items-center">
            <div className="lg:col-span-6 space-y-6">
              <h2 className="text-3xl sm:text-4xl font-sans font-extrabold text-[#29202B] dark:text-[#F3EEE8] tracking-tight leading-tight">
                Spot wardrobe gaps{' '}
                <span className="text-[#743C49] dark:text-[#D5A6A0]">
                  before you shop.
                </span>
              </h2>
              <p className="text-sm sm:text-base text-[#6D7068] dark:text-[#A89E9B] font-sans leading-relaxed">
                See which missing basics unlock the most new outfits with clothes you already have.
              </p>
              <div className="space-y-3 pt-1">
                <div className="p-4 bg-[#FAF6F0] dark:bg-[#1A151C] border border-[#DCD4CC] dark:border-[#392F3E] rounded-[4px]">
                  <h4 className="text-xs font-bold text-[#29202B] dark:text-[#F3EEE8]">
                    Wardrobe Gap Analysis
                  </h4>
                  <p className="text-[11px] text-[#6D7068] dark:text-[#A89E9B] mt-0.5 font-sans">
                    Finds missing foundation garments that multiply your current outfit combinations.
                  </p>
                </div>
                <div className="p-4 bg-[#FAF6F0] dark:bg-[#1A151C] border border-[#DCD4CC] dark:border-[#392F3E] rounded-[4px]">
                  <h4 className="text-xs font-bold text-[#29202B] dark:text-[#F3EEE8]">
                    Outfit Compatibility Check
                  </h4>
                  <p className="text-[11px] text-[#6D7068] dark:text-[#A89E9B] mt-0.5 font-sans">
                    Ask your wardrobe assistant how a prospective piece pairs with what you already own.
                  </p>
                </div>
              </div>
            </div>

            <div className="lg:col-span-6 relative">
              <div className="rounded-[4px] overflow-hidden border border-[#DCD4CC] dark:border-[#392F3E] shadow-xl aspect-[16/10] bg-[#FAF6F0] dark:bg-[#1A151C]">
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
        </div>
      </section>

      {/* SECTION 7 — FINAL CTA */}
      <section className="border-t border-[#DCD4CC] dark:border-[#392F3E] bg-[#F3EEE8] dark:bg-[#1A151C] py-20 sm:py-28 text-center transition-colors">
        <div className="max-w-3xl mx-auto px-6 space-y-6">
          <h2 className="text-3xl sm:text-5xl font-sans font-extrabold text-[#29202B] dark:text-[#F3EEE8] tracking-tight leading-[1.1]">
            Ready to simplify{' '}
            <span className="text-[#743C49] dark:text-[#D5A6A0]">
              getting dressed?
            </span>
          </h2>
          <p className="text-sm sm:text-base text-[#6D7068] dark:text-[#A89E9B] max-w-lg mx-auto leading-relaxed font-sans">
            Create your digital wardrobe in minutes and get personalized outfits every day.
          </p>

          <div className="pt-2 flex flex-col sm:flex-row items-center justify-center gap-3.5">
            <button
              onClick={() => navigate(isAuthenticated ? '/home' : '/signup')}
              className="inline-flex items-center justify-center gap-3 px-9 py-3.5 rounded-[3px] bg-[#29202B] dark:bg-[#F3EEE8] text-[#FFFFFF] dark:text-[#29202B] text-xs font-sans font-semibold uppercase tracking-[0.16em] hover:bg-[#743C49] dark:hover:bg-[#FFFFFF] transition-all duration-200 shadow-md cursor-pointer group"
            >
              <span>{isAuthenticated ? 'Open TailorBird' : 'Create Free Account'}</span>
              <ArrowRight className="w-4 h-4 transition-transform group-hover:translate-x-1" />
            </button>
            {!isAuthenticated && (
              <button
                onClick={() => navigate('/login')}
                className="inline-flex items-center justify-center px-9 py-3.5 rounded-[3px] border border-[#29202B] dark:border-[#F3EEE8] text-[#29202B] dark:text-[#F3EEE8] text-xs font-sans font-semibold uppercase tracking-[0.16em] hover:bg-[#29202B] hover:text-white dark:hover:bg-[#F3EEE8] dark:hover:text-[#29202B] transition-all duration-200 cursor-pointer shadow-2xs"
              >
                Sign In
              </button>
            )}
          </div>
        </div>
      </section>

      {/* FOOTER */}
      <footer className="border-t border-[#DCD4CC] dark:border-[#392F3E] py-12 bg-[#FFFFFF] dark:bg-[#1A151C] text-xs text-[#6D7068] dark:text-[#A89E9B] transition-colors">
        <div className="max-w-7xl mx-auto px-6 space-y-8">
          <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-6 pb-6 border-b border-[#DCD4CC] dark:border-[#392F3E]">
            <TailorBirdLogo size="sm" onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })} />
            <p className="text-xs font-sans text-[#6D7068] dark:text-[#A89E9B] max-w-md">
              Personal wardrobe organizer, daily outfit planner, and weekly rotation assistant.
            </p>
          </div>

          <div className="flex flex-col sm:flex-row items-center justify-between gap-4 text-[11px] font-sans">
            <span>&copy; {new Date().getFullYear()} TailorBird. All rights reserved.</span>
            <div className="flex items-center gap-6">
              <a href="#wardrobe" className="hover:text-[#29202B] dark:hover:text-[#F3EEE8]">Wardrobe</a>
              <a href="#features" className="hover:text-[#29202B] dark:hover:text-[#F3EEE8]">Features</a>
              <a href="#occasions" className="hover:text-[#29202B] dark:hover:text-[#F3EEE8]">Occasions</a>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
};
