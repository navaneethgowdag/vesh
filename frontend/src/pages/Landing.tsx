import React, { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion, useScroll, useSpring, useTransform } from 'framer-motion';
import { ArrowRight, Menu, X } from 'lucide-react';
import { TailorBirdLogo } from '../components/brand/TailorBirdLogo';
import { useApp } from '../context/AppContext';

// Reuses the landing page's existing illustrative photography.
// For production, serve licensed local versions through your image CDN.
const photo = (id: string, width = 900) =>
  'https://images.unsplash.com/' + id + '?auto=format&fit=crop&w=' + width + '&q=80';

const images = {
  wardrobe: 'photo-1558769132-cb1aea458c5e',
  wardrobeRack: 'photo-1567401893414-76b7b1e5a7a5',
  foldedClothes: 'photo-1489987707025-afc232f7ea0f',
  uploadClothes: 'photo-1523381210434-271e8be1f52b',
  shirt: 'photo-1596755094514-f87e34085b2c',
  pants: 'photo-1624378439575-d8705ad7ae80',
  shoes: 'photo-1549298916-b41d501d3772',
  jacket: 'photo-1591047139829-d91aecb6caea',
  collection: 'photo-1445205170230-053b83016050',
};

const links = [
  ['#wardrobe', 'Wardrobe'],
  ['#how-it-works', 'How it works'],
  ['#features', 'Outfit planning'],
  ['#occasions', 'Occasions'],
  ['#smart-shopping', 'Gap guide'],
] as const;

const ease = [0.22, 1, 0.36, 1] as const;

function Photo({
  id, alt, className = '', eager = false, width = 900, sizes = '(max-width: 640px) 90vw, (max-width: 1023px) 48vw, 36vw',
}: {
  id: string; alt: string; className?: string; eager?: boolean; width?: number; sizes?: string;
}) {
  const [failed, setFailed] = useState(false);
  if (failed) {
    return (
      <div role="img" aria-label={alt + ' — image unavailable'} className={'tb-photo-fallback ' + className}>
        {alt}
      </div>
    );
  }
  return (
    <img
      src={photo(id, width)}
      srcSet={[320, 480, 640, 900, 1280].map(w => photo(id, w) + ' ' + w + 'w').join(', ')}
      sizes={sizes}
      alt={alt}
      loading={eager ? 'eager' : 'lazy'}
      decoding="async"
      fetchPriority={eager ? 'high' : 'auto'}
      className={className}
      onError={() => setFailed(true)}
    />
  );
}

function Reveal({ children, className = '' }: { children: React.ReactNode; className?: string }) {
  return (
    <motion.div
      className={className}
      initial={{ opacity: 0, y: 22 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, amount: 0.08 }}
      transition={{ duration: 0.55, ease }}
    >
      {children}
    </motion.div>
  );
}

const outfit = [
  { label: 'Shirt', image: images.shirt },
  { label: 'Pants', image: images.pants },
  { label: 'Shoes', image: images.shoes },
] as const;

const storyPanels = [
  {
    step: '01',
    title: 'It starts with what you own.',
    body: 'Shirts, pants, jackets, dresses, traditional wear and shoes — already in your closet.',
    bg: '#F5F1E8',
    fg: '#232923',
    items: [
      { label: 'Shirt', image: images.shirt, from: { x: -42, y: 0, rotate: -6 } },
      { label: 'Pants', image: images.pants, from: { x: 0, y: 42, rotate: 4 } },
      { label: 'Jacket', image: images.jacket, from: { x: 36, y: -32, rotate: 5 } },
      { label: 'Shoes', image: images.shoes, from: { x: 36, y: 36, rotate: -4 } },
    ],
  },
  {
    step: '02',
    title: 'Your closet, organized.',
    body: 'Upload your clothes and keep your entire wardrobe in one place.',
    bg: '#EBD386',
    fg: '#232923',
    items: [
      { label: 'Wardrobe Rack', image: images.wardrobeRack, from: { x: -32, y: 18, rotate: -4 } },
      { label: 'Folded Wardrobe', image: images.foldedClothes, from: { x: 0, y: 36, rotate: 3 } },
      { label: 'Closet Rail', image: images.wardrobe, from: { x: 24, y: -26, rotate: -3 } },
      { label: 'Sorted Pieces', image: images.uploadClothes, from: { x: 32, y: 26, rotate: 4 } },
    ],
  },
  {
    step: '03',
    title: 'Every day, a new way to wear it.',
    body: 'Clothing pieces come together in natural order — Shirt, Jacket, Pants, Shoes.',
    bg: '#A3B8CE',
    fg: '#1D2927',
    items: [
      { label: 'Shirt', image: images.shirt, from: { x: -24, y: -16, rotate: -3 } },
      { label: 'Jacket', image: images.jacket, from: { x: 0, y: -24, rotate: 2 } },
      { label: 'Pants', image: images.pants, from: { x: 0, y: 24, rotate: -2 } },
      { label: 'Shoes', image: images.shoes, from: { x: 24, y: 28, rotate: 3 } },
    ],
  },
  {
    step: '04',
    title: 'A whole week, thoughtfully styled.',
    body: 'See seven days of planned outfits at a glance.',
    bg: '#E3B29D',
    fg: '#232923',
    isWeekDemo: true,
    items: [
      { label: 'Mon', image: images.shirt, from: { x: 0, y: 16, rotate: 0 } },
      { label: 'Tue', image: images.jacket, from: { x: 0, y: 16, rotate: 0 } },
      { label: 'Wed', image: images.pants, from: { x: 0, y: 16, rotate: 0 } },
    ],
  },
  {
    step: '05',
    title: 'Styled for your real life.',
    body: 'Work, travel, celebrations, weather and calendar events — all from your own wardrobe.',
    bg: '#DCE7E2',
    fg: '#23483E',
    items: [
      { label: 'Work', image: 'photo-1507679799987-c73779587ccf', from: { x: -28, y: 18, rotate: -3 } },
      { label: 'Everyday', image: 'photo-1490481651871-ab68de25d43d', from: { x: 0, y: 30, rotate: 2 } },
      { label: 'Travel', image: 'photo-1485230895905-ec40ba36b9bc', from: { x: 18, y: -22, rotate: -2 } },
      { label: 'Celebrations', image: 'photo-1610030469983-98e550d6193c', from: { x: 28, y: 22, rotate: 3 } },
    ],
  },
] as const;

// Measure the real horizontal travel. This uses native scrolling, not wheel interception.
// Works when the document scrolls or the router renders this page inside a scroll container.
function bindStoryScroll(section: HTMLElement, stage: HTMLElement, viewport: HTMLElement, track: HTMLElement) {
  const desktop = window.matchMedia('(min-width: 768px)');
  const panels = Array.from(track.querySelectorAll<HTMLElement>('.tb-h-panel'));
  const progressBar = section.querySelector<HTMLElement>('.tb-progress-track > div');
  const header = section.closest('.tb-landing')?.querySelector<HTMLElement>('.tb-header');
  let scrollRoot: HTMLElement | null = null;
  let travel = 0;
  let pinOffset = 0;
  let viewWidth = 0;
  let panelStarts: number[] = [];
  let prevEntries: number[] = [];
  let targetX = 0;
  let currentX = 0;
  let frame = 0;
  let measureFrame = 0;
  let mode: 'scroll' | 'swipe' | 'static' = 'static';

  const clamp = (v: number, min: number, max: number) => Math.min(max, Math.max(min, v));

  function findScrollRoot() {
    for (let el = section.parentElement; el && el !== document.body && el !== document.documentElement; el = el.parentElement) {
      const overflow = getComputedStyle(el).overflowY;
      if (/(auto|scroll|overlay)/.test(overflow) && el.scrollHeight > el.clientHeight + 1) return el;
    }
    return null;
  }

  function step() {
    frame = 0;
    if (mode !== 'scroll') return;
    const diff = targetX - currentX;
    if (Math.abs(diff) < 0.4) {
      currentX = targetX;
    } else {
      currentX += diff * 0.22;
      frame = requestAnimationFrame(step);
    }

    track.style.transform = `translate3d(${-currentX.toFixed(2)}px, 0, 0)`;
    if (progressBar) {
      const p = travel ? currentX / travel : 0;
      progressBar.style.transform = `scaleX(${p.toFixed(4)})`;
    }

    for (let i = 0; i < panels.length; i++) {
      const left = panelStarts[i] - currentX;
      const entered = clamp((viewWidth - left) / Math.max(1, viewWidth * 0.55), 0, 1);
      const eased = 1 - Math.pow(1 - entered, 3);
      if (Math.abs(eased - (prevEntries[i] ?? -1)) > 0.015 || (eased === 1 && prevEntries[i] !== 1)) {
        prevEntries[i] = eased;
        panels[i].style.setProperty('--tb-entry', eased.toFixed(3));
      }
    }
  }

  function draw() {
    if (mode !== 'scroll') return;
    const rootTop = scrollRoot ? scrollRoot.getBoundingClientRect().top + scrollRoot.clientTop : 0;
    const sectionTop = section.getBoundingClientRect().top;
    targetX = clamp(rootTop + pinOffset - sectionTop, 0, travel);
    if (!frame) frame = requestAnimationFrame(step);
  }

  function queueDraw() {
    draw();
  }

  function measure() {
    measureFrame = 0;
    scrollRoot = findScrollRoot();
    const rootHeight = scrollRoot ? scrollRoot.clientHeight : document.documentElement.clientHeight;
    const headerInsideRoot = header && (!scrollRoot || scrollRoot.contains(header));
    pinOffset = headerInsideRoot ? header!.getBoundingClientRect().height : 0;
    const usableHeight = rootHeight - pinOffset;
    section.style.setProperty('--tb-pin-top', pinOffset + 'px');
    section.style.setProperty('--tb-stage-height', Math.max(0, usableHeight) + 'px');
    viewWidth = viewport.clientWidth;
    section.style.setProperty('--tb-view-width', viewWidth + 'px');

    // Keep horizontal scroll-story active on desktop/laptop viewports.
    mode = desktop.matches && usableHeight >= 450 && viewWidth >= 740 ? 'scroll' : 'swipe';
    section.dataset.mode = mode;
    if (mode === 'scroll') {
      viewport.scrollLeft = 0;
      travel = Math.max(0, track.offsetWidth - viewport.clientWidth);
      panelStarts = panels.map(panel => panel.offsetLeft);
      prevEntries = panels.map(() => -1);
      const stageHeight = stage.offsetHeight;
      // Keep scroll mode active on standard Windows 125%/150% DPI viewports; only fall back if severely clipped.
      if (stageHeight > usableHeight + 48 || travel <= 0) {
        mode = 'swipe';
        section.dataset.mode = mode;
      } else {
        section.style.height = Math.max(stageHeight, usableHeight) + travel + 'px';
        const rootTop = scrollRoot ? scrollRoot.getBoundingClientRect().top + scrollRoot.clientTop : 0;
        const sectionTop = section.getBoundingClientRect().top;
        targetX = clamp(rootTop + pinOffset - sectionTop, 0, travel);
        currentX = targetX;
        if (!frame) frame = requestAnimationFrame(step);
        return;
      }
    }
    section.style.removeProperty('height');
    track.style.removeProperty('transform');
    if (progressBar) progressBar.style.removeProperty('transform');
    panels.forEach(panel => panel.style.setProperty('--tb-entry', '1'));
  }

  function queueMeasure() {
    if (!measureFrame) measureFrame = requestAnimationFrame(measure);
  }
  // Capture scroll events from nested application scroll areas as well as the document.
  window.addEventListener('scroll', queueDraw, { passive: true, capture: true });
  window.addEventListener('resize', queueMeasure, { passive: true });
  desktop.addEventListener('change', queueMeasure);
  const observer = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(queueMeasure) : undefined;
  observer?.observe(viewport);
  observer?.observe(track);
  observer?.observe(stage);
  if (header) observer?.observe(header);
  let disposed = false;
  document.fonts?.ready.then(() => { if (!disposed) queueMeasure(); });
  measure();
  return () => {
    disposed = true;
    observer?.disconnect();
    window.removeEventListener('scroll', queueDraw, true);
    window.removeEventListener('resize', queueMeasure);
    desktop.removeEventListener('change', queueMeasure);
    cancelAnimationFrame(frame);
    cancelAnimationFrame(measureFrame);
  };
}

const weekDemoDays = [
  { day: 'Mon', bg: '#EBD386', image: images.shirt, alt: 'Monday shirt' },
  { day: 'Tue', bg: '#A3B8CE', image: images.jacket, alt: 'Tuesday jacket' },
  { day: 'Wed', bg: '#F5F1E8', image: images.pants, alt: 'Wednesday pants' },
  { day: 'Thu', bg: '#DCE7E2', image: images.wardrobeRack, alt: 'Thursday outfit' },
  { day: 'Fri', bg: '#E6D8E2', image: images.shoes, alt: 'Friday shoes' },
  { day: 'Sat', bg: '#EDE4D0', image: images.foldedClothes, alt: 'Saturday casual' },
  { day: 'Sun', bg: '#C8DFDC', image: images.collection, alt: 'Sunday look' },
] as const;

function WardrobeStory() {
  const sectionRef = useRef<HTMLElement | null>(null);
  const stageRef = useRef<HTMLDivElement | null>(null);
  const viewportRef = useRef<HTMLDivElement | null>(null);
  const trackRef = useRef<HTMLDivElement | null>(null);
  const [activeWeekDay, setActiveWeekDay] = useState(1);

  useEffect(() => {
    const section = sectionRef.current;
    const stage = stageRef.current;
    const viewport = viewportRef.current;
    const track = trackRef.current;
    if (!section || !stage || !viewport || !track) return;
    return bindStoryScroll(section, stage, viewport, track);
  }, []);

  const slide = (direction: number) => {
    const viewport = viewportRef.current;
    if (!viewport) return;
    viewport.scrollBy({ left: direction * viewport.clientWidth * 0.82, behavior: 'smooth' });
  };

  return (
    <section id="wardrobe" ref={sectionRef} className="tb-story" data-mode="static">
      <div className="tb-story-sticky" ref={stageRef}>
        <div className="tb-wrap tb-story-top">
          <h2 className="tb-display">Same clothes.<br />New outfits.</h2>
          <p className="tb-story-sub">See how your wardrobe becomes a new outfit every day.</p>
        </div>
        <div
          className="tb-h-viewport"
          ref={viewportRef}
          aria-label="How TailorBird works"
          tabIndex={0}
        >
          <div className="tb-h-track" ref={trackRef}>
            {storyPanels.map((panel) => (
              <article key={panel.step} className="tb-h-panel" style={{ backgroundColor: panel.bg, color: panel.fg }}>
                <div className="tb-h-panel-head">
                  <span className="tb-h-step">{panel.step}</span>
                  <h3>{panel.title}</h3>
                  <p>{panel.body}</p>
                </div>
                {'isWeekDemo' in panel && panel.isWeekDemo ? (
                  <div
                    className="tb-week-demo"
                    aria-label="Illustrative seven-day outfit plan"
                    onMouseLeave={() => setActiveWeekDay(1)}
                  >
                    {weekDemoDays.map((item, i) => {
                      const isActive = activeWeekDay === i;
                      return (
                        <div
                          key={item.day}
                          className={'tb-week-strip' + (isActive ? ' is-active' : '')}
                          style={{ backgroundColor: item.bg }}
                          onMouseEnter={() => setActiveWeekDay(i)}
                          onFocus={() => setActiveWeekDay(i)}
                          onClick={() => setActiveWeekDay(i)}
                          tabIndex={0}
                        >
                          <span>{item.day}</span>
                          <div className="tb-week-photo">
                            <Photo id={item.image} alt={item.alt} width={400} sizes="120px" />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <div className="tb-h-panel-grid" style={{ '--tb-items': panel.items.length } as React.CSSProperties}>
                    {panel.items.map((it, idx) => (
                      <figure key={it.label} className="tb-h-card" style={{
                        '--tb-from-x': it.from.x + 'px',
                        '--tb-from-y': it.from.y + 'px',
                        '--tb-from-rotate': it.from.rotate + 'deg',
                        '--tb-stagger': idx * 0.09,
                      } as React.CSSProperties}>
                        <div><Photo id={it.image} alt={it.label} width={640} sizes="(max-width: 767px) 40vw, 18vw" /></div>
                        <figcaption>{it.label}</figcaption>
                      </figure>
                    ))}
                  </div>
                )}
              </article>
            ))}
          </div>
        </div>
        <div className="tb-wrap tb-story-footer">
          <div className="tb-progress-track" aria-hidden="true"><div /></div>
          <div className="tb-swipe-controls">
            <button type="button" onClick={() => slide(-1)} aria-label="Previous story panel">← Previous</button>
            <button type="button" onClick={() => slide(1)} aria-label="Next story panel">Next →</button>
          </div>
        </div>
      </div>
    </section>
  );
}

const occasions = [
  { title: 'Work', id: 'photo-1507679799987-c73779587ccf' },
  { title: 'Everyday', id: 'photo-1490481651871-ab68de25d43d' },
  { title: 'Travel', id: 'photo-1485230895905-ec40ba36b9bc' },
  { title: 'Celebrations', id: 'photo-1610030469983-98e550d6193c' },
  { title: 'Evenings', id: 'photo-1515886657613-9f3515b0c78f' },
];

export const Landing: React.FC = () => {
  const navigate = useNavigate();
  const { isAuthenticated } = useApp();
  const [menuOpen, setMenuOpen] = useState(false);
  const reduce = false;
  const heroRef = useRef<HTMLElement | null>(null);

  const { scrollYProgress } = useScroll();
  const scrollScaleX = useSpring(scrollYProgress, { stiffness: 160, damping: 28, restDelta: 0.001 });

  const { scrollYProgress: heroScroll } = useScroll({
    target: heroRef,
    offset: ['start start', 'end start'],
  });
  const heroArtY = useTransform(heroScroll, [0, 1], reduce ? [0, 0] : [0, 42]);
  const heroNoteY = useTransform(heroScroll, [0, 1], reduce ? [0, 0] : [0, -24]);
  const heroSwatchY = useTransform(heroScroll, [0, 1], reduce ? [0, 0] : [0, -34]);

  const start = () => {
    setMenuOpen(false);
    navigate(isAuthenticated ? '/daily-fit' : '/signup');
  };
  const secondary = () => {
    setMenuOpen(false);
    navigate(isAuthenticated ? '/wardrobe' : '/login');
  };

  const top = () => window.scrollTo({ top: 0, behavior: reduce ? 'auto' : 'smooth' });

  return (
    <div className="tb-landing">
      <style>{styles}</style>
      <header className="tb-header" onKeyDown={event => { if (event.key === 'Escape') setMenuOpen(false); }}>
        <div className="tb-wrap tb-nav">
          <TailorBirdLogo size="md" onClick={top} />
          <nav aria-label="Main navigation" className="tb-desktop-nav">
            {links.map(([href, label]) => <a key={href} href={href}>{label}</a>)}
          </nav>
          <div className="tb-desktop-actions">
            {!isAuthenticated && <button type="button" className="tb-plain-button" onClick={secondary}>Sign in</button>}
            <button type="button" className="tb-button" onClick={start}>{isAuthenticated ? 'Open app' : 'Get started'} <ArrowRight size={16} aria-hidden="true" /></button>
          </div>
          <button type="button" className="tb-menu-button" aria-label={menuOpen ? 'Close navigation' : 'Open navigation'} aria-expanded={menuOpen} aria-controls="tb-mobile-menu" onClick={() => setMenuOpen(v => !v)}>
            {menuOpen ? <X size={24} /> : <Menu size={24} />}
          </button>
        </div>
        {!reduce && <motion.div className="tb-scroll-bar" style={{ scaleX: scrollScaleX }} aria-hidden="true" />}
        {menuOpen && (
          <nav id="tb-mobile-menu" aria-label="Mobile navigation" className="tb-mobile-menu tb-wrap">
            {links.map(([href, label]) => <a key={href} href={href} onClick={() => setMenuOpen(false)}>{label}</a>)}
            <button type="button" className="tb-button" onClick={start}>{isAuthenticated ? 'Open app' : 'Get started'}</button>
            {!isAuthenticated && <button type="button" className="tb-plain-button" onClick={secondary}>Sign in</button>}
          </nav>
        )}
      </header>

      <main>
        <section ref={heroRef} className="tb-hero tb-wrap" aria-labelledby="tb-title">
          <div className="tb-hero-copy">
            <motion.h1
              id="tb-title"
              className="tb-display"
              initial={reduce ? false : { opacity: 0, y: 24 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: reduce ? 0 : 0.6, ease }}
            >
              Your wardrobe.<br /><span>More to wear.</span>
            </motion.h1>
            <motion.p
              className="tb-intro"
              initial={reduce ? false : { opacity: 0, y: 18 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: reduce ? 0 : 0.55, delay: reduce ? 0 : 0.1, ease }}
            >
              Upload photos of your clothes, get personalized outfits and plan what to wear every day.
            </motion.p>
            <motion.div
              className="tb-actions"
              initial={reduce ? false : { opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: reduce ? 0 : 0.5, delay: reduce ? 0 : 0.18, ease }}
            >
              <button type="button" className="tb-button" onClick={start}>{isAuthenticated ? 'See today’s outfit' : 'Create your wardrobe'} <ArrowRight size={18} aria-hidden="true" /></button>
              <button type="button" className="tb-outline" onClick={secondary}>{isAuthenticated ? 'My wardrobe' : 'Sign in'}</button>
            </motion.div>
          </div>
          <motion.div
            className="tb-hero-art"
            style={{ y: heroArtY }}
            initial={reduce ? false : { opacity: 0, y: 24, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            transition={{ duration: reduce ? 0 : 0.65, delay: reduce ? 0 : 0.08, ease }}
          >
            <div className="tb-hero-photo"><Photo id={images.wardrobe} alt="Clothing collection arranged on a rail" width={1280} eager /></div>
            <motion.div className="tb-hero-note" style={{ y: heroNoteY }}>Your clothes.<br /><strong>Your combinations.</strong></motion.div>
            <motion.div className="tb-hero-swatch" style={{ y: heroSwatchY }} aria-hidden="true" />
          </motion.div>
        </section>

        <WardrobeStory />

        <section id="how-it-works" className="tb-section tb-wrap">
          <Reveal>
            <h2 className="tb-display">Getting dressed, simplified.</h2>
            <div className="tb-process">
              {[
                { title: 'Upload your clothes', desc: 'Photograph the pieces you own.', id: images.uploadClothes, alt: 'Neatly folded clothes ready to upload', tone: 'peach' },
                { title: 'Organize your wardrobe', desc: 'Clothes are sorted by category, color and other useful details.', id: images.wardrobeRack, alt: 'Organized clothing rack in a wardrobe', tone: 'blue' },
                { title: 'Get dressed', desc: 'See outfits chosen for your day and your weekly plans.', id: images.shirt, alt: 'Styled shirt ready to wear', tone: 'yellow' },
              ].map((step, index) => (
                <motion.article
                  key={step.title}
                  initial={reduce ? false : { opacity: 0, y: 28 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true, amount: 0.2 }}
                  transition={{ duration: reduce ? 0 : 0.52, delay: reduce ? 0 : index * 0.12, ease }}
                  whileHover={reduce ? undefined : { y: -4 }}
                >
                  <div className={'tb-process-photo tb-' + step.tone}><Photo id={step.id} alt={step.alt} width={640} /></div>
                  <div className="tb-step-heading"><span>Step {index + 1}</span><h3>{step.title}</h3></div>
                  <p>{step.desc}</p>
                </motion.article>
              ))}
            </div>
          </Reveal>
        </section>

        <section id="features" className="tb-feature">
          <Reveal className="tb-wrap tb-feature-grid">
            <div>
              <h2 className="tb-display">A fit for<br />every day.</h2>
              <p>Get outfits from your own clothes, matched to your routine, weather and occasions.</p>
              <dl className="tb-feature-list">
                {[
                  { dt: 'Daily Fit', dd: 'Know what to wear today.' },
                  { dt: 'Weekly Planner', dd: 'Plan the week and rotate pieces.' },
                  { dt: 'Wear & laundry log', dd: 'Keep track of worn and unavailable clothes.' },
                ].map((item, idx) => (
                  <motion.div
                    key={item.dt}
                    initial={reduce ? false : { opacity: 0, x: -16 }}
                    whileInView={{ opacity: 1, x: 0 }}
                    viewport={{ once: true, amount: 0.25 }}
                    transition={{ duration: reduce ? 0 : 0.45, delay: reduce ? 0 : idx * 0.09, ease }}
                  >
                    <dt>{item.dt}</dt>
                    <dd>{item.dd}</dd>
                  </motion.div>
                ))}
              </dl>
            </div>
            <motion.div
              className="tb-feature-visual"
              initial={reduce ? false : { opacity: 0, y: 24, scale: 0.97 }}
              whileInView={{ opacity: 1, y: 0, scale: 1 }}
              viewport={{ once: true, amount: 0.2 }}
              transition={{ duration: reduce ? 0 : 0.55, ease }}
            >
              <p className="tb-feature-label">Example • Daily Fit</p>
              <div className="tb-feature-outfit">
                {outfit.map((item, idx) => (
                  <motion.figure
                    key={item.label}
                    initial={reduce ? false : { opacity: 0, y: 20 }}
                    whileInView={{ opacity: 1, y: 0 }}
                    viewport={{ once: true, amount: 0.2 }}
                    transition={{ duration: reduce ? 0 : 0.45, delay: reduce ? 0 : 0.1 + idx * 0.1, ease }}
                    whileHover={reduce ? undefined : { y: -4 }}
                  >
                    <div><Photo id={item.image} alt={item.label} width={480} sizes="(max-width: 767px) 28vw, 14vw" /></div>
                    <figcaption>{item.label}</figcaption>
                  </motion.figure>
                ))}
              </div>
              <p className="tb-feature-caption">Smart casual · Workday</p>
            </motion.div>
          </Reveal>
        </section>

        <section id="occasions" className="tb-section tb-wrap">
          <Reveal>
            <div className="tb-section-heading">
              <h2 className="tb-display">Dress for the moment.</h2>
              <p>From everyday wear to celebrations. Keep special pieces in your Occasion Vault.</p>
            </div>
            <div className="tb-occasions">
              {occasions.map((occasion, idx) => (
                <motion.figure
                  key={occasion.title}
                  initial={reduce ? false : { opacity: 0, y: 26 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true, amount: 0.15 }}
                  transition={{ duration: reduce ? 0 : 0.48, delay: reduce ? 0 : idx * 0.08, ease }}
                  whileHover={reduce ? undefined : { y: -5 }}
                >
                  <div><Photo id={occasion.id} alt={occasion.title + ' clothing inspiration'} width={640} sizes="(max-width: 767px) 48vw, 19vw" /></div>
                  <figcaption>{occasion.title}</figcaption>
                </motion.figure>
              ))}
            </div>
          </Reveal>
        </section>

        <section id="smart-shopping" className="tb-gap">
          <Reveal className="tb-wrap tb-gap-grid">
            <motion.div
              className="tb-gap-photo"
              initial={reduce ? false : { opacity: 0, x: -24, scale: 0.97 }}
              whileInView={{ opacity: 1, x: 0, scale: 1 }}
              viewport={{ once: true, amount: 0.25 }}
              transition={{ duration: reduce ? 0 : 0.58, ease }}
            >
              <Photo id={images.collection} alt="Clothing collection" />
            </motion.div>
            <motion.div
              initial={reduce ? false : { opacity: 0, x: 24 }}
              whileInView={{ opacity: 1, x: 0 }}
              viewport={{ once: true, amount: 0.25 }}
              transition={{ duration: reduce ? 0 : 0.58, delay: reduce ? 0 : 0.08, ease }}
            >
              <h2 className="tb-display">Buy less.<br />Wear more.</h2>
              <p>Use Wardrobe Gap to see what is missing from your closet. Check how a new piece could work with the clothes you already own.</p>
              <button type="button" className="tb-button" onClick={start}>{isAuthenticated ? 'Open app' : 'Get started'} <ArrowRight size={16} aria-hidden="true" /></button>
            </motion.div>
          </Reveal>
        </section>

        <section className="tb-final">
          <Reveal className="tb-wrap">
            <h2 className="tb-display">Meet your wardrobe again.</h2>
            <p>Make more of the clothes you already have.</p>
            <button type="button" className="tb-button" onClick={start}>{isAuthenticated ? 'Open TailorBird' : 'Create your wardrobe'} <ArrowRight size={18} aria-hidden="true" /></button>
          </Reveal>
        </section>
      </main>

      <footer className="tb-footer">
        <div className="tb-wrap">
          <TailorBirdLogo size="sm" onClick={top} />
          <nav aria-label="Footer navigation">{links.map(([href, label]) => <a key={href} href={href}>{label}</a>)}</nav>
          <small>© {new Date().getFullYear()} TailorBird.</small>
        </div>
      </footer>
    </div>
  );
};

// Scoped to Landing. No changes to global styles or other application pages.
// Uses the project's existing fonts, if installed, and readable system fallbacks.
const styles = `
.tb-landing{--canvas:#F5F1E8;--ink:#232923;--muted:#61685e;--forest:#23483E;--line:#D9D4C8;--terracotta:#C96C4B;--yellow:#EBD386;background:var(--canvas);color:var(--ink);font-family:"General Sans",system-ui,sans-serif;line-height:1.5;min-height:100vh}
.dark .tb-landing{--canvas:#1b2420;--ink:#f5f1e8;--muted:#c2ccc3;--forest:#23483e;--line:#48534d}
.tb-landing *{box-sizing:border-box}
.tb-landing section[id]{scroll-margin-top:90px}
.tb-landing h1,.tb-landing h2,.tb-landing h3,.tb-landing p,.tb-landing figure,.tb-landing dl,.tb-landing dd{margin:0}
.tb-landing a{color:inherit;text-decoration:none}
.tb-landing button{font:inherit;cursor:pointer}
.tb-landing img{display:block;width:100%;height:100%;object-fit:cover;object-position:center 22%}
.tb-landing :focus-visible{outline:3px solid #C96C4B;outline-offset:4px}
.tb-wrap{width:min(100% - 64px,1280px);margin-inline:auto}
.tb-display{font-family:"Barlow Condensed","Arial Narrow","General Sans",system-ui,sans-serif;font-weight:700;font-size:clamp(2.65rem,6vw,6rem);line-height:0.99;letter-spacing:-0.035em;text-wrap:balance}
.tb-header{position:sticky;top:0;z-index:50;background:var(--canvas);border-bottom:1px solid var(--line)}
.tb-scroll-bar{position:absolute;left:0;right:0;bottom:-1px;height:2.5px;background:var(--terracotta);transform-origin:left;pointer-events:none}
.tb-nav{display:flex;align-items:center;justify-content:space-between;gap:20px;min-height:74px}
.tb-desktop-nav,.tb-desktop-actions{display:flex;align-items:center;gap:22px}
.tb-desktop-nav a,.tb-footer a{font-size:14px;white-space:nowrap}
.tb-desktop-nav a:hover,.tb-footer a:hover{text-decoration:underline;text-underline-offset:5px}
.tb-button,.tb-outline,.tb-plain-button{min-height:46px;display:inline-flex;align-items:center;justify-content:center;gap:10px;padding:12px 18px;border-radius:5px;border:1px solid transparent;font-weight:600!important;line-height:1.25;transition:background .18s,color .18s,transform .18s}
.tb-button{background:var(--forest);color:#fff}
.tb-button:hover{background:#356354;transform:translateY(-2px)}
.tb-button:active,.tb-outline:active{transform:translateY(1px)}
.tb-button svg{flex-shrink:0;transition:transform .18s}
.tb-button:hover svg{transform:translateX(3px)}
.tb-outline{background:transparent;color:var(--ink);border-color:var(--ink)}
.tb-outline:hover{background:var(--line)}
.tb-plain-button{background:transparent;color:var(--ink);padding:8px 4px}
.tb-plain-button:hover{text-decoration:underline}
.tb-menu-button,.tb-mobile-menu{display:none}
.tb-hero{padding-block:clamp(36px,6vw,100px);display:grid;grid-template-columns:1fr 1.02fr;gap:clamp(24px,5vw,76px);align-items:center}
.tb-hero .tb-display{font-size:clamp(3rem,7.1vw,7.6rem)}
.tb-hero .tb-display span{color:#A64D32}
.dark .tb-hero .tb-display span{color:#F0A98C}
.tb-intro{font-size:clamp(1rem,1.4vw,1.25rem);color:var(--muted);max-width:470px;margin-top:24px!important}
.tb-actions{display:flex;gap:12px;flex-wrap:wrap;margin-top:28px}
.tb-hero-art{position:relative;min-width:0;padding:0 0 28px 24px}
.tb-hero-art:before{content:"";position:absolute;inset:28px 24px 0 0;background:#EBD386;border-radius:4px}
.tb-hero-photo{aspect-ratio:4/4.3;position:relative;overflow:hidden;background:#D9D4C8;border-radius:4px}
.tb-hero-note{position:absolute;bottom:0;right:0;background:#23483E;color:#fff;padding:clamp(12px,2.4vw,24px);font-size:clamp(.8rem,1.4vw,1.1rem)}
.tb-hero-swatch{position:absolute;top:18px;left:8px;width:24px;height:24px;background:#C96C4B;border-radius:50%}
.tb-photo-fallback{width:100%;height:100%;display:grid;place-items:center;background:#E7E3D9;color:#23483E;text-align:center;padding:12px}
.tb-story{background:#23483E;color:#F5F1E8;position:relative;overflow:clip;--tb-progress:0}
.tb-story-sticky{position:relative;display:flex;flex-direction:column;justify-content:center;gap:20px;padding-block:28px}
.tb-story[data-mode="scroll"] .tb-story-sticky{position:sticky;top:var(--tb-pin-top,74px);min-height:var(--tb-stage-height)}
.tb-story-top{display:flex;align-items:flex-end;justify-content:space-between;gap:20px;flex-wrap:wrap}
.tb-story-top .tb-display{font-size:clamp(2.35rem,5vw,5rem)}
.tb-story-sub{max-width:360px;color:#DCE7E2;font-size:15px}
.tb-h-viewport{width:100%;min-width:0;overflow-x:auto;overscroll-behavior-x:contain;scroll-snap-type:x mandatory;scroll-padding-inline:24px;-webkit-overflow-scrolling:touch}
.tb-h-track{position:relative;display:flex;gap:20px;width:max-content;min-width:100%;padding-inline:max(24px,calc((var(--tb-view-width,100vw) - 1280px)/2))}
.tb-story[data-mode="scroll"] .tb-h-viewport{overflow:hidden;scroll-snap-type:none}
.tb-story[data-mode="scroll"] .tb-h-track{will-change:transform}
.tb-h-panel{--tb-entry:1;width:min(78vw,690px);flex:0 0 auto;scroll-snap-align:start;border-radius:6px;padding:clamp(16px,2vw,26px);display:flex;flex-direction:column;justify-content:space-between;gap:14px;min-width:0}
.tb-h-panel-head{display:grid;gap:6px}
.tb-h-step{font-size:12px;font-weight:700;opacity:.65}
.tb-h-panel-head h3{font-family:"Barlow Condensed","Arial Narrow",sans-serif;font-size:clamp(1.65rem,3vw,2.5rem);line-height:1;font-weight:700}
.tb-h-panel-head p{font-size:14px;opacity:.88;max-width:55ch}
.tb-h-panel-grid{display:grid;grid-template-columns:repeat(var(--tb-items,3),minmax(0,1fr));gap:10px;align-items:end}
.tb-h-card{min-width:0;--tb-local-entry:clamp(0,calc((var(--tb-entry) - var(--tb-stagger,0)) / (1 - var(--tb-stagger,0))),1)}
.tb-story[data-mode="scroll"] .tb-h-card{opacity:calc(.6 + .4 * var(--tb-local-entry));transform:translate3d(calc(var(--tb-from-x,0px) * (1 - var(--tb-local-entry))),calc(var(--tb-from-y,0px) * (1 - var(--tb-local-entry))),0) rotate(calc(var(--tb-from-rotate,0deg) * (1 - var(--tb-local-entry))))}
.tb-h-card>div{aspect-ratio:3/4;max-height:200px;overflow:hidden;border-radius:4px;background:rgba(35,41,35,.08)}
.tb-h-panel-grid:has(.tb-h-card:only-child) .tb-h-card>div{aspect-ratio:16/9;max-height:200px}
.tb-h-card img{width:100%;height:100%;object-fit:cover;transition:transform .3s ease}
@media(hover:hover){.tb-h-card:hover img{transform:scale(1.04)}}
.tb-h-card figcaption{font-size:13px;font-weight:600;margin-top:6px;text-align:center}
.tb-week-demo{display:flex;gap:5px;flex:1;min-height:190px;min-width:0}
.tb-week-strip{display:flex;flex:1 1 0;flex-direction:column;min-width:0;border-radius:3px;padding:5px;border:1px solid #23292322;overflow:hidden;gap:5px;font-size:10px;font-weight:600;color:#232923;transition:flex .38s cubic-bezier(.22,1,.36,1),box-shadow .25s ease;cursor:pointer}
.tb-week-strip.is-active{flex:2.8 1 0;box-shadow:0 6px 16px rgba(35,41,35,.14)}
.tb-week-photo{min-height:0;flex:1;overflow:hidden;border-radius:2px;opacity:.45;transition:opacity .3s ease,transform .35s ease}
.tb-week-strip.is-active .tb-week-photo{opacity:1}
.tb-week-strip.is-active .tb-week-photo img{transform:scale(1.03)}
.tb-progress-track{height:3px;background:rgba(245,241,232,.25);overflow:hidden;border-radius:2px;display:none}
.tb-story[data-mode="scroll"] .tb-progress-track{display:block}
.tb-progress-track div{height:100%;background:#EBD386;transform-origin:left;transform:scaleX(var(--tb-progress,0))}
.tb-swipe-controls{display:flex;justify-content:space-between;gap:8px}
.tb-swipe-controls button{background:transparent;color:#F5F1E8;border:1px solid #F5F1E866;padding:8px 12px;min-height:44px;border-radius:4px}
.tb-story[data-mode="scroll"] .tb-swipe-controls,.tb-story[data-mode="static"] .tb-swipe-controls{display:none}
.tb-story[data-mode="static"] .tb-h-track{width:100%;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));padding-inline:24px}
.tb-story[data-mode="static"] .tb-h-panel{width:100%}
.tb-story[data-mode="static"] .tb-h-viewport{overflow:visible;scroll-snap-type:none}
.tb-section{padding-block:clamp(62px,9vw,125px)}
.tb-section-heading{display:grid;grid-template-columns:1.2fr .8fr;align-items:end;gap:30px}
.tb-section-heading p,.tb-process p{color:var(--muted)}
.tb-process{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:24px;margin-top:42px}
.tb-process article,.tb-occasions figure{min-width:0}
.tb-process-photo{aspect-ratio:4/3;overflow:hidden;border-radius:4px}
.tb-process-photo img,.tb-occasions img,.tb-gap-photo img{transition:transform .35s}
.tb-peach{background:#E3B29D}.tb-blue{background:#A3B8CE}.tb-yellow{background:#EBD386}
.tb-step-heading{margin-top:18px;display:grid;gap:4px}
.tb-step-heading span{font-size:13px;color:var(--muted)}
.tb-step-heading h3{font-size:clamp(1.1rem,1.8vw,1.5rem);font-weight:650}
.tb-process p{font-size:15px;margin-top:6px!important}
.tb-feature{background:#23483E;color:#F5F1E8;padding-block:clamp(60px,8vw,110px)}
.tb-feature-grid{display:grid;grid-template-columns:.85fr 1.15fr;align-items:center;gap:clamp(26px,6vw,85px)}
.tb-feature-grid>div>p{margin-top:20px;color:#e4ece6;max-width:410px}
.tb-feature-list{margin-top:25px!important}
.tb-feature-list>div{padding:15px 0;border-top:1px solid #688579}
.tb-feature-list dt{font-weight:650}
.tb-feature-list dd{font-size:14px;color:#e4ece6}
.tb-feature-visual{padding:clamp(14px,2vw,28px);border-radius:4px;background:#A3B8CE;color:#1d332b;min-width:0}
.tb-feature-visual .tb-feature-label{color:#1d332b;font-weight:650;margin:0 0 16px!important}
.tb-feature-outfit{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;text-align:center}
.tb-feature-outfit figure>div{aspect-ratio:3/4;overflow:hidden;background:#D9E1E1;border-radius:3px}
.tb-feature-outfit figcaption{font-size:13px;font-weight:600;margin:8px 0}
.tb-feature-visual .tb-feature-caption{font-size:13px;color:#1d332b;margin-top:10px!important}
.tb-occasions{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:16px;margin-top:36px}
.tb-occasions figure>div{aspect-ratio:3/4;overflow:hidden;border-radius:4px;background:#D9D4C8}
.tb-occasions figcaption{margin-top:10px;font-size:clamp(.9rem,1.4vw,1.2rem);font-weight:600}
.tb-gap{background:#E3B29D;color:#302C27;padding-block:clamp(46px,7vw,100px)}
.tb-gap-grid{display:grid;grid-template-columns:1fr 1fr;align-items:center;gap:clamp(24px,7vw,110px)}
.tb-gap-photo{aspect-ratio:5/4;background:#F5F1E8;overflow:hidden;border-radius:4px}
.tb-gap p{max-width:440px;margin-block:20px 24px!important}
.tb-final{padding-block:clamp(64px,9vw,125px);text-align:center}
.tb-final p{color:var(--muted);margin-block:18px 24px!important}
.tb-footer{border-top:1px solid var(--line);padding:28px 0;color:var(--muted)}
.tb-footer>.tb-wrap{display:flex;gap:24px;align-items:center;justify-content:space-between;flex-wrap:wrap}
.tb-footer nav{display:flex;flex-wrap:wrap;gap:16px}
@media(hover:hover){.tb-process-photo:hover img,.tb-occasions figure:hover img,.tb-gap-photo:hover img{transform:scale(1.035)}}
@media(max-width:1120px){
  .tb-desktop-nav,.tb-desktop-actions{display:none}
  .tb-menu-button{display:grid;place-items:center;width:46px;height:46px;color:var(--ink);background:transparent;border:1px solid var(--line);border-radius:4px}
  .tb-mobile-menu{display:grid;padding-block:14px 20px;gap:8px}
  .tb-mobile-menu>a{padding:10px 0;min-height:44px;border-bottom:1px solid var(--line)}
}
@media(max-width:767px){
  .tb-wrap{width:calc(100% - 32px)}
  .tb-nav{min-height:64px}
  .tb-hero,.tb-story-layout,.tb-feature-grid,.tb-gap-grid,.tb-section-heading{grid-template-columns:minmax(0,1fr)}
  .tb-hero .tb-display{font-size:clamp(2.9rem,10vw,4.4rem)}
  .tb-hero-art{padding:0 0 16px 16px}
  .tb-hero-art:before{inset:16px 16px 0 0}
  .tb-hero-photo{aspect-ratio:4/4.2}
  .tb-actions{display:grid;grid-template-columns:minmax(0,1fr)}
  .tb-story-sticky{padding-block:36px}
  .tb-h-track{padding-inline:16px;gap:12px}
  .tb-h-viewport{scroll-padding-inline:16px}
  .tb-h-panel{width:84vw}
  .tb-h-panel-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
  .tb-h-panel-grid:has(.tb-h-card:only-child){grid-template-columns:1fr}
  .tb-h-card>div{aspect-ratio:4/4.4;max-height:none}
  .tb-h-panel-grid:has(.tb-h-card:only-child) .tb-h-card>div{aspect-ratio:4/3;max-height:none}
  .tb-week-demo{flex:1;min-height:240px}
  .tb-story[data-mode="static"] .tb-h-track{padding-inline:16px}
  .tb-process{grid-template-columns:minmax(0,1fr);gap:28px;margin-top:25px}
  .tb-process-photo{aspect-ratio:4/3}
  .tb-occasions{grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
  .tb-occasions figure:last-child{grid-column:1/-1;max-width:100%}
  .tb-occasions figure:last-child>div{aspect-ratio:4/3}
  .tb-gap-photo{order:2;aspect-ratio:4/3}
  .tb-footer>.tb-wrap{align-items:flex-start;flex-direction:column}
  .tb-footer nav{gap:12px}
}
@media(max-height:840px){.tb-story-sticky{gap:12px;padding-block:14px}.tb-h-panel{padding:14px 18px;gap:10px}.tb-h-card>div,.tb-h-panel-grid:has(.tb-h-card:only-child) .tb-h-card>div{max-height:155px}.tb-week-demo{height:140px}}
`;
