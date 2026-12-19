import { STYLE_AESTHETICS } from '../../constants/stylePreferences';
import { useEffect, useState, useId } from 'react';
import { api } from '../../services/api';
import { useApp } from '../../context/AppContext';
import { ClothingItem } from '../../types';
import { useSignedMediaUrl } from '../../utils/mediaDelivery';
import { FALLBACK_POST_IMAGE } from '../../utils/imageUrl';
import { toCanonicalOccasionId } from '../../constants/occasions';
import options from '../../data/classMappings.json';
import { CanonicalOccasionSelector } from './CanonicalOccasionSelector';
import { Button } from '../ui/Button';

const articles = [
  ...new Set([
    ...options.article_type,
    'Polo shirt',
    'Suit jacket',
    'Two-piece suit',
    'Three-piece suit',
    'Pantsuit',
    'Gown',
    'Kurta',
    'Kurta-pajama set',
    'Traditional shirt',
    'Dhoti',
    'Saree',
    'Saree blouse',
    'Petticoat',
    'Sherwani',
    'Bandhgala',
    'Nehru jacket',
    'Lehenga skirt',
    'Lehenga set',
    'Dupatta',
    'Salwar kameez set',
    'Sharara set',
    'Co-ord set',
    'Anarkali',
    'Indo-Western set',
    'Mojari',
    'Raincoat',
    'Windbreaker',
    'Umbrella',
  ]),
].sort();

interface Props {
  id: string;
  item?: ClothingItem;
  preview?: string | null;
  onSaved: () => void;
  onBusy?: (busy: boolean) => void;
}

interface Draft {
  article: string;
  color: string;
  pattern: string;
  style: string;
  source: string;
  score?: number;
  seasons: string[];
  occasions: string[];
  luxury: boolean;
  structure: string;
  included: string[];
  weight: string;
  resistant: string;
  finalized: boolean;
  name: string;
}

function toggle(values: string[], key: string) {
  return values.includes(key) ? values.filter((v) => v !== key) : [...values, key];
}

export function GarmentReview({ id, item, preview, onSaved, onBusy }: Props) {
  const { refreshData, showToast } = useApp();
  const [draft, setDraft] = useState<Draft>();
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const uid = useId();
  const { src, handleImageError } = useSignedMediaUrl(
    item?.originalImageUrl || api.clothing.getOriginalImageUrl(id),
    FALLBACK_POST_IMAGE,
    item?.mediaAssetId,
    item?.signedImageUrl,
  );

  useEffect(() => {
    let active = true;
    setDraft(undefined);
    setError(false);
    api.clothing
      .getAttributes(id)
      .then((data) => {
        if (!active) return;
        const c = data.current_attributes;
        const info = c.category_specific || {};
        const selected = c.suitable_occasions?.length ? c.suitable_occasions : c.usages || [];
        setDraft({
          article: c.article_type || c.sub_category || c.category || '',
          color: c.base_colour || c.color || '',
          pattern: c.pattern || '',
          style: c.style || '',
          source: c.attribute_source?.article_type || '',
          score: c.confidence?.article_type,
          seasons: c.seasons?.length ? c.seasons : c.season ? c.season.split(/,\s*/) : [],
          occasions: [...new Set<string>(selected.map(toCanonicalOccasionId).filter(Boolean))],
          luxury: c.is_vault_item ?? c.is_luxury ?? false,
          structure: info.structure || '',
          included: info.included_components || [],
          resistant: info.water_resistant == null ? '' : String(info.water_resistant),
          weight: info.weight || '',
          finalized: data.is_finalized,
          name: /\.(jpg|jpeg|png|heic|webp|avif)$/i.test(c.name || '') ? '' : c.name || '',
        });
      })
      .catch(() => {
        if (active) setError(true);
      });
    return () => {
      active = false;
    };
  }, [id, revision]);

  if (error) return <Button onClick={() => setRevision((n) => n + 1)}>Retry loading garment</Button>;
  if (!draft) return <p role="status">Loading garment…</p>;
  const d = draft;
  const change = (patch: Partial<Draft>) => setDraft({ ...d, ...patch });
  const ambiguous = /suit|kurta|lehenga|saree|sari|salwar|sharara|anarkali|co.ord|indo.western|set/i.test(
    d.article,
  );
  const layer = /jacket|coat|windbreaker|cardigan|blazer|outerwear/i.test(d.article);
  const water = layer || /boot|shoe|footwear|trainer|sneaker|bag|hat|gloves/i.test(d.article);
  const pieces = /lehenga/i.test(d.article)
    ? ['indian_blouse', 'indian_dupatta']
    : /saree|sari/i.test(d.article) && !/blouse/i.test(d.article)
      ? ['indian_blouse']
      : [];
  const save = async () => {
    setBusy(true);
    onBusy?.(true);
    try {
      const values = {
        name: d.name.trim() || [d.color, d.article].filter(Boolean).join(' '),
        article_type: d.article.trim(),
        base_colour: d.color.trim() || undefined,
        style: d.style.trim(),
        pattern: d.pattern.trim() || undefined,
        seasons: d.seasons,
        suitable_occasions: d.occasions,
        is_luxury: d.luxury,
        is_vault_item: d.luxury,
        wear_tier: d.luxury ? 'luxury_special' : 'daily',
        wardrobe_groups: [d.luxury ? 'luxury_special' : 'daily_work'],
        category_specific: {
          structure: ambiguous ? d.structure : '',
          included_components: d.included.filter((k) => pieces.includes(k)),
          weight: layer ? d.weight || null : null,
          water_resistant: water && d.resistant ? d.resistant === 'true' : null,
        },
      };
      if (d.finalized) await api.clothing.updateAttributes(id, values);
      else await api.clothing.finalize(id, values);
      await refreshData(true);
      showToast('Garment saved', 'success');
      onSaved();
    } catch (e) {
      showToast(e instanceof Error ? e.message : 'Could not save garment', 'info');
    } finally {
      setBusy(false);
      onBusy?.(false);
    }
  };
  const style =
    'mt-1 block w-full border rounded-md px-3 py-2.5 font-normal bg-white dark:bg-[#171A18] border-[#DDD8CC] dark:border-[#454B48] focus:ring-2 focus:ring-[#C4A75A]';
  return (
    <div className="grid gap-5 md:grid-cols-[minmax(0,1fr)_minmax(0,2fr)] text-sm text-[#232923] dark:text-[#F5F1E8]">
      <aside className="self-start rounded-lg overflow-hidden border border-[#DDD8CC] dark:border-[#343B36] bg-[#F5F1E8] dark:bg-[#171A18] md:sticky md:top-4">
        <img
          src={preview || src}
          onError={handleImageError}
          alt={d.name || d.article || 'Uploaded garment'}
          className="w-full h-44 md:h-64 object-contain p-3"
        />
        <div className="p-4 border-t border-stone-300 dark:border-stone-700">
          <p className="text-xs uppercase tracking-widest">
            {d.finalized ? 'Wardrobe item' : 'Review details'}
          </p>
          <h3 className="font-serif text-xl break-words">{d.article || 'Choose a clothing type'}</h3>
          <p>{[d.color, d.pattern].filter(Boolean).join(' · ')}</p>
          {d.source === 'ai_predicted' && typeof d.score === 'number' && d.score >= 0 && d.score <= 1 && (
            <p className="text-xs mt-2">Type confidence {Math.round(d.score * 100)}%</p>
          )}
        </div>
      </aside>
      <fieldset
        disabled={busy}
        className="space-y-4 min-w-0 p-4 md:p-5 rounded-lg border border-[#DDD8CC] dark:border-[#343B36] bg-white dark:bg-[#1F2421]"
      >
        <div>
          <h3 className="font-serif text-xl">Garment features</h3>
          <p className="text-xs opacity-75">
            Check the suggested details and change anything that looks wrong.
          </p>
        </div>
        <label className="block">
          Item name
          <input
            className={style}
            value={d.name}
            maxLength={100}
            placeholder={[d.color, d.article].join(' ')}
            onChange={(e) => change({ name: e.target.value })}
          />
        </label>
        <label className="block">
          Clothing type
          <input
            className={style}
            list={uid + 'article'}
            value={d.article}
            onChange={(e) => change({ article: e.target.value, structure: '', included: [] })}
          />
          <datalist id={uid + 'article'}>
            {articles.map((a) => (
              <option key={a} value={a} />
            ))}
          </datalist>
        </label>
        {ambiguous && (
          <label className="block">
            What does this item include?
            <select
              className={style}
              value={d.structure}
              onChange={(e) => change({ structure: e.target.value })}
            >
              <option value="">Use clothing type</option>
              <option value="set">Complete set</option>
              <option value="individual">Individual garment</option>
              <option value="outerwear">Jacket or layer only</option>
              <option value="western_dress">Full-body garment</option>
            </select>
          </label>
        )}
        {d.structure !== 'set' &&
          pieces.map((key) => (
            <label key={key} className="block">
              <input
                type="checkbox"
                checked={d.included.includes(key)}
                onChange={() => change({ included: toggle(d.included, key) })}
              />{' '}
              Includes {key.replace('indian_', '')}
            </label>
          ))}
        <div className="grid grid-cols-2 gap-3">
          <label>
            Color
            <input
              className={style}
              list={uid + 'color'}
              value={d.color}
              onChange={(e) => change({ color: e.target.value })}
            />
            <datalist id={uid + 'color'}>
              {options.base_colour.map((c) => (
                <option key={c} value={c} />
              ))}
            </datalist>
          </label>
          <label>
            Pattern
            <input
              className={style}
              list={uid + 'pattern'}
              value={d.pattern}
              onChange={(e) => change({ pattern: e.target.value })}
            />
            <datalist id={uid + 'pattern'}>
              {options.pattern.map((p) => (
                <option key={p} value={p} />
              ))}
            </datalist>
          </label>
        </div>
        <label className="block">
          Style (optional)
          <input
            className={style}
            list={uid + 'style'}
            value={d.style}
            maxLength={50}
            placeholder="Choose a style or type your own"
            onChange={(e) => change({ style: e.target.value })}
          />
          <datalist id={uid + 'style'}>
            {STYLE_AESTHETICS.map((s) => (
              <option key={s.id} value={s.id} />
            ))}
          </datalist>
        </label>
        <fieldset>
          <legend className="mb-2">Suitable seasons</legend>
          {[...new Set([...options.season, 'All Seasons', ...d.seasons])].map((s) => (
            <label
              key={s}
              className="inline-flex items-center gap-1.5 border rounded-full px-3 py-2 mr-2 mb-2 has-[:checked]:bg-[#23483E] has-[:checked]:text-white"
            >
              <input
                type="checkbox"
                checked={d.seasons.includes(s)}
                onChange={() =>
                  change({
                    seasons:
                      s === 'All Seasons'
                        ? d.seasons.includes(s)
                          ? []
                          : [s]
                        : toggle(
                            d.seasons.filter((v) => v !== 'All Seasons'),
                            s,
                          ),
                  })
                }
              />{' '}
              {s}
            </label>
          ))}
        </fieldset>
        {layer && (
          <label className="block">
            Layer weight
            <select className={style} value={d.weight} onChange={(e) => change({ weight: e.target.value })}>
              <option value="">Unknown</option>
              <option value="light">Lightweight</option>
              <option value="heavy">Heavy</option>
            </select>
          </label>
        )}
        {water && (
          <label className="block">
            Water-resistant?
            <select
              className={style}
              value={d.resistant}
              onChange={(e) => change({ resistant: e.target.value })}
            >
              <option value="">Unknown</option>
              <option value="true">Yes</option>
              <option value="false">No</option>
            </select>
          </label>
        )}
        <CanonicalOccasionSelector
          selectedOccasions={d.occasions}
          onChange={(occasions) => change({ occasions })}
        />
        <fieldset>
          <legend className="mb-2">Wardrobe collection</legend>
          {['Daily Rotation', 'Luxury Clothing'].map((title, index) => (
            <label key={title} className="mr-4 inline-block">
              <input
                type="radio"
                name={uid}
                checked={d.luxury === Boolean(index)}
                onChange={() => change({ luxury: Boolean(index) })}
              />{' '}
              {title}
            </label>
          ))}
          {d.luxury && <p className="mt-1">Available in Occasion Vault only.</p>}
        </fieldset>
        <Button
          className="w-full"
          type="button"
          onClick={save}
          disabled={!d.article.trim() || busy}
          isLoading={busy}
        >
          {d.finalized ? 'Save changes' : 'Add to wardrobe'}
        </Button>
      </fieldset>
    </div>
  );
}
