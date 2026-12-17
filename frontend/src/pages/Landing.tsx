import React, { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion, useReducedMotion, useScroll, useTransform } from 'framer-motion';
import { ArrowRight, Menu, X } from 'lucide-react';
import { TailorBirdLogo } from '../components/brand/TailorBirdLogo';
import { useApp } from '../context/AppContext';

// Reuses the landing page's existing illustrative photography.
// For production, serve licensed local versions through your image CDN.
const photo = (id: string, width = 900) =>
  'https://images.unsplash.com/' + id + '?auto=format&fit=crop&w=' + width + '&q=80';

const images = {
  wardrobe: 'photo-1558769132-cb1aea458c5e',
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
  const reduce = useReducedMotion();
  return (
    <motion.div
      className={className}
      initial={reduce ? false : { opacity: 0, y: 22 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, amount: 0.12 }}
      transition={{ duration: reduce ? 0 : 0.55, ease }}
    >
      {children}
    </motion.div>
  );
}

const outfit = [
  { label: 'Shirt', image: images.shirt, color: '#EBD386', offset: 38, rotation: -5 },
  { label: 'Pants', image: images.pants, color: '#A3B8CE', offset: -25, rotation: 4 },
  { label: 'Shoes', image: images.shoes, color: '#E3B29D', offset: 48, rotation: -4 },
] as const;

function OutfitPiece({ item, progress, reduce }: {
  item: typeof outfit[number];
  progress: ReturnType<typeof useScroll>['scrollYProgress'];
  reduce: boolean;
}) {
  const y = useTransform(progress, [0, 0.28, 0.68], [item.offset, item.offset, 0]);
  const rotate = useTransform(progress, [0, 0.28, 0.68], [item.rotation, item.rotation, 0]);
  return (
    <motion.figure className="tb-piece" style={reduce ? undefined : { y, rotate }}>
      <div className="tb-piece-image" style={{ backgroundColor: item.color }}>
        <Photo id={item.image} alt={item.label} width={640} sizes="(max-width: 767px) 28vw, 15vw" />
      </div>
      <figcaption>{item.label}</figcaption>
    </motion.figure>
  );
}

// An explicitly illustrative example, not an AI generation action.
// No scroll listener fetches data or triggers recommendations.
function WardrobeStory() {
  const ref = useRef<HTMLElement | null>(null);
  const reduce = Boolean(useReducedMotion());
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start start', 'end end'] });
  const progress = useTransform(scrollYProgress, [0, 0.75], [0, 1]);
  return (
    <section id="wardrobe" ref={ref} className="tb-story">
      <div className="tb-story-sticky">
        <div className="tb-wrap tb-story-layout">
          <div className="tb-story-copy">
            <h2 className="tb-display">Same clothes.<br />New outfits.</h2>
            <p>Upload your clothing photos. TailorBird organizes them and suggests combinations from your own wardrobe.</p>
            <a href="#how-it-works" className="tb-text-link">See how it works <ArrowRight size={16} aria-hidden="true" /></a>
          </div>
          <div className="tb-story-board">
            <div className="tb-board-head">
              <span>Example outfit</span>
              <span className="tb-board-small">From your closet</span>
            </div>
            <div className="tb-pieces">
              {outfit.map(item => <OutfitPiece key={item.label} item={item} progress={scrollYProgress} reduce={reduce} />)}
            </div>
            <div className="tb-progress-track" aria-hidden="true">
              <motion.div style={{ scaleX: reduce ? 1 : progress }} />
            </div>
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
  const reduce = Boolean(useReducedMotion());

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
        {menuOpen && (
          <nav id="tb-mobile-menu" aria-label="Mobile navigation" className="tb-mobile-menu tb-wrap">
            {links.map(([href, label]) => <a key={href} href={href} onClick={() => setMenuOpen(false)}>{label}</a>)}
            <button type="button" className="tb-button" onClick={start}>{isAuthenticated ? 'Open app' : 'Get started'}</button>
            {!isAuthenticated && <button type="button" className="tb-plain-button" onClick={secondary}>Sign in</button>}
          </nav>
        )}
      </header>

      <main>
        <section className="tb-hero tb-wrap" aria-labelledby="tb-title">
          <div className="tb-hero-copy">
            <h1 id="tb-title" className="tb-display">
              Your wardrobe.<br /><span>More to wear.</span>
            </h1>
            <p className="tb-intro">Upload photos of your clothes, get personalized outfits and plan what to wear every day.</p>
            <div className="tb-actions">
              <button type="button" className="tb-button" onClick={start}>{isAuthenticated ? 'See today’s outfit' : 'Create your wardrobe'} <ArrowRight size={18} aria-hidden="true" /></button>
              <button type="button" className="tb-outline" onClick={secondary}>{isAuthenticated ? 'My wardrobe' : 'Sign in'}</button>
            </div>
          </div>
          <motion.div className="tb-hero-art" initial={reduce ? false : { y: 12 }} animate={{ y: 0 }} transition={{ duration: reduce ? 0 : 0.45, ease }}>
            <div className="tb-hero-photo"><Photo id={images.wardrobe} alt="Clothing collection arranged on a rail" width={1280} eager /></div>
            <div className="tb-hero-note">Your clothes.<br /><strong>Your combinations.</strong></div>
            <div className="tb-hero-swatch" aria-hidden="true" />
          </motion.div>
        </section>

        <WardrobeStory />

        <section id="how-it-works" className="tb-section tb-wrap">
          <Reveal>
            <h2 className="tb-display">Getting dressed, simplified.</h2>
            <div className="tb-process">
              {[
                { title: 'Upload your clothes', desc: 'Photograph the pieces you own.', id: images.jacket, tone: 'peach' },
                { title: 'Organize your wardrobe', desc: 'Clothes are sorted by category, color and other useful details.', id: images.collection, tone: 'blue' },
                { title: 'Get dressed', desc: 'See outfits chosen for your day and your weekly plans.', id: images.shirt, tone: 'yellow' },
              ].map((step, index) => (
                <article key={step.title}>
                  <div className={'tb-process-photo tb-' + step.tone}><Photo id={step.id} alt={step.title === 'Upload your clothes' ? 'Jacket' : step.title === 'Organize your wardrobe' ? 'Clothing collection' : 'Shirt'} width={640} /></div>
                  <div className="tb-step-heading"><span>Step {index + 1}</span><h3>{step.title}</h3></div>
                  <p>{step.desc}</p>
                </article>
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
                <div><dt>Daily Fit</dt><dd>Know what to wear today.</dd></div>
                <div><dt>Weekly Planner</dt><dd>Plan the week and rotate pieces.</dd></div>
                <div><dt>Wear &amp; laundry log</dt><dd>Keep track of worn and unavailable clothes.</dd></div>
              </dl>
            </div>
            <div className="tb-feature-visual">
              <p className="tb-feature-label">Example • Daily Fit</p>
              <div className="tb-feature-outfit">
                {outfit.map(item => (
                  <figure key={item.label}>
                    <div><Photo id={item.image} alt={item.label} width={480} sizes="(max-width: 767px) 28vw, 14vw" /></div>
                    <figcaption>{item.label}</figcaption>
                  </figure>
                ))}
              </div>
              <p className="tb-feature-caption">Smart casual · Workday</p>
            </div>
          </Reveal>
        </section>

        <section id="occasions" className="tb-section tb-wrap">
          <Reveal>
            <div className="tb-section-heading">
              <h2 className="tb-display">Dress for the moment.</h2>
              <p>From everyday wear to celebrations. Keep special pieces in your Occasion Vault.</p>
            </div>
            <div className="tb-occasions">
              {occasions.map(occasion => (
                <figure key={occasion.title}>
                  <div><Photo id={occasion.id} alt={occasion.title + ' clothing inspiration'} width={640} sizes="(max-width: 767px) 48vw, 19vw" /></div>
                  <figcaption>{occasion.title}</figcaption>
                </figure>
              ))}
            </div>
          </Reveal>
        </section>

        <section id="smart-shopping" className="tb-gap">
          <Reveal className="tb-wrap tb-gap-grid">
            <div className="tb-gap-photo"><Photo id={images.collection} alt="Clothing collection" /></div>
            <div>
              <h2 className="tb-display">Buy less.<br />Wear more.</h2>
              <p>Use Wardrobe Gap to see what is missing from your closet. Check how a new piece could work with the clothes you already own.</p>
              <button type="button" className="tb-button" onClick={start}>{isAuthenticated ? 'Open app' : 'Get started'} <ArrowRight size={16} aria-hidden="true" /></button>
            </div>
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
.tb-landing img{display:block;width:100%;height:100%;object-fit:cover}
.tb-landing :focus-visible{outline:3px solid #C96C4B;outline-offset:4px}
.tb-wrap{width:min(100% - 64px,1280px);margin-inline:auto}
.tb-display{font-family:"Barlow Condensed","Arial Narrow","General Sans",system-ui,sans-serif;font-weight:700;font-size:clamp(2.65rem,6vw,6rem);line-height:0.99;letter-spacing:-0.035em;text-wrap:balance}
.tb-header{position:sticky;top:0;z-index:50;background:var(--canvas);border-bottom:1px solid var(--line)}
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
.tb-story{background:#EBD386;color:#23483E;min-height:150vh;position:relative}
.tb-story-sticky{position:sticky;top:74px;min-height:calc(100vh - 74px);display:grid;align-items:center;padding-block:54px}
.tb-story-layout{display:grid;grid-template-columns:.78fr 1.22fr;gap:clamp(24px,5vw,80px);align-items:center}
.tb-story-copy p{font-size:1.05rem;max-width:390px;margin-block:20px!important}
.tb-text-link{display:inline-flex;align-items:center;gap:8px;font-weight:600;text-decoration:underline!important;text-underline-offset:4px;min-height:44px}
.tb-story-board{min-width:0;background:#F5F1E8;border:1px solid #D7C8A2;padding:clamp(14px,2.3vw,30px);border-radius:5px;overflow:hidden}
.tb-board-head{display:flex;justify-content:space-between;gap:8px;align-items:center;font-weight:600;margin-bottom:28px}
.tb-board-small{font-size:12px;font-weight:400}
.tb-pieces{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:clamp(6px,1vw,14px);padding-block:42px 54px}
.tb-piece{min-width:0;position:relative}
.tb-piece-image{aspect-ratio:3/4;overflow:hidden;border-radius:3px}
.tb-piece figcaption{text-align:center;font-size:14px;font-weight:600;margin-top:8px}
.tb-progress-track{height:3px;background:#DDD8CC;overflow:hidden}
.tb-progress-track div{height:100%;background:#23483E;transform-origin:left}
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
  .tb-wrap{width:calc(100% - 36px)}
  .tb-nav{min-height:64px}
  .tb-hero,.tb-story-layout,.tb-feature-grid,.tb-gap-grid,.tb-section-heading{grid-template-columns:minmax(0,1fr)}
  .tb-hero .tb-display{font-size:clamp(2.9rem,10vw,4.4rem)}
  .tb-hero-art{padding:0 0 16px 16px}
  .tb-hero-art:before{inset:16px 16px 0 0}
  .tb-hero-photo{aspect-ratio:5/4}
  .tb-actions{display:grid;grid-template-columns:minmax(0,1fr)}
  .tb-story{min-height:auto}
  .tb-story-sticky{position:static;min-height:0;padding-block:52px}
  .tb-piece{transform:none!important}
  .tb-pieces{padding-block:5px 14px}
  .tb-progress-track{display:none}
  .tb-board-head{margin-bottom:12px}
  .tb-process{grid-template-columns:minmax(0,1fr);gap:32px;margin-top:25px}
  .tb-process-photo{aspect-ratio:16/10}
  .tb-occasions{grid-template-columns:repeat(2,minmax(0,1fr));gap:15px}
  .tb-occasions figure:last-child{grid-column:1/-1;max-width:100%}
  .tb-occasions figure:last-child>div{aspect-ratio:2/1}
  .tb-gap-photo{order:2;aspect-ratio:16/10}
  .tb-footer>.tb-wrap{align-items:flex-start;flex-direction:column}
  .tb-footer nav{gap:12px}
}
@media(max-height:650px){.tb-story{min-height:auto}.tb-story-sticky{position:static;min-height:0}.tb-piece{transform:none!important}.tb-progress-track{display:none}}
@media(prefers-reduced-motion:reduce){
  .tb-landing *,.tb-landing *:before,.tb-landing *:after{animation:none!important;transition:none!important;scroll-behavior:auto!important}
  .tb-story{min-height:auto}.tb-story-sticky{position:static;min-height:0}.tb-piece{transform:none!important}.tb-progress-track{display:none}
}
`;
