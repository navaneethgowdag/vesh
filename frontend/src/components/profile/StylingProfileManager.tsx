import { useEffect, useState } from 'react';
import { api } from '../../services/api';
import { useApp } from '../../context/AppContext';
import { Button } from '../ui/Button';
import {
  OCCUPATION_OPTIONS,
  STYLE_AESTHETICS,
  COLOR_PALETTES,
  OCCASIONS_LIST,
} from '../../constants/stylePreferences';

type Day = { day: string; activity: string; dress_code: string; time_range: string };
type Profile = {
  lifestyle_occupation: { occupation: string; details: Record<string, string> };
  weekly_routine: Day[];
  fashion_preferences: {
    styles: string[];
    preferred_colors: string[];
    disliked_colors: string[];
    fits: string[];
    comfort_vs_appearance: string;
    simple_vs_experimental: string;
  };
  occasion_preferences: { regular_occasions: string[] };
  shopping_preferences: {
    budget_tier: string;
    shopping_philosophy: string;
    preferred_platforms: string[];
    preferred_categories: string[];
  };
  recommendation_settings: {
    comfort_priority: number;
    repeat_frequency: string;
    familiar_vs_new: string;
    variety_preference: string;
  };
};
const days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const codes = [
  'Smart Casual',
  'Business Casual',
  'Business Formal',
  'Tech Casual',
  'Uniform / Scrubs',
  'Casual',
  'Formal',
  'Activewear',
  'Festive',
];
const field =
  'block w-full min-w-0 mt-1 rounded border border-stone-300 dark:border-stone-600 p-2 text-sm bg-white dark:bg-[#171A18]';
const card =
  'space-y-4 rounded-lg border border-stone-200 dark:border-stone-700 bg-white dark:bg-[#1F2421] p-5 min-w-0';
const label = (v: string) => v.replace(/_/g, ' ').replace(/^./, (x) => x.toUpperCase());

function Choices({
  title,
  options,
  values,
  onChange,
}: {
  title: string;
  options: string[];
  values: string[];
  onChange: (v: string[]) => void;
}) {
  return (
    <fieldset>
      <legend className="mb-2 font-medium">{title}</legend>
      <div className="flex flex-wrap gap-2">
        {[...new Set([...options, ...values])].map((v) => (
          <button
            type="button"
            key={v}
            aria-pressed={values.includes(v)}
            className="border rounded-full px-3 py-2 text-xs aria-pressed:bg-[#23483E] aria-pressed:text-white"
            onClick={() => onChange(values.includes(v) ? values.filter((x) => x !== v) : [...values, v])}
          >
            {v}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

function Select({
  title,
  value,
  options,
  onChange,
}: {
  title: string;
  value: string;
  options: string[];
  onChange: (v: string) => void;
}) {
  return (
    <label className="block min-w-0">
      {title}
      <select className={field} value={value || ''} onChange={(e) => onChange(e.target.value)}>
        {[...new Set([...options, value || ''])].map((v) => (
          <option key={v} value={v}>
            {v ? label(v) : 'Use default'}
          </option>
        ))}
      </select>
    </label>
  );
}

export function StylingProfileManager() {
  const { showToast } = useApp();
  const [saved, setSaved] = useState<Profile>();
  const [profile, setProfile] = useState<Profile>();
  const [error, setError] = useState('');
  const [revision, retry] = useState(0);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    setError('');
    api.users
      .getStylingProfile()
      .then((data) => {
        if (active) {
          setSaved(data);
          setProfile(data);
        }
      })
      .catch(() => {
        if (active) setError('Could not load your preferences.');
      });
    return () => {
      active = false;
    };
  }, [revision]);
  if (!profile || !saved)
    return error ? (
      <div role="alert">
        {error} <button onClick={() => retry(revision + 1)}>Retry</button>
      </div>
    ) : (
      <p role="status">Loading preferences…</p>
    );
  const {
    lifestyle_occupation: life,
    weekly_routine: routine,
    fashion_preferences: fashion,
    shopping_preferences: shopping,
    occasion_preferences: occasions,
    recommendation_settings: settings,
  } = profile;
  const details = life.details || {};
  const update = (patch: Partial<Profile>) => setProfile({ ...profile, ...patch });
  const detail = (key: string, value: string) =>
    update({ lifestyle_occupation: { ...life, details: { ...details, [key]: value } } });
  const style = (patch: Partial<typeof fashion>) => update({ fashion_preferences: { ...fashion, ...patch } });
  const tune = (patch: Partial<typeof settings>) =>
    update({ recommendation_settings: { ...settings, ...patch } });
  const keys = [
    'lifestyle_occupation',
    'weekly_routine',
    'fashion_preferences',
    'occasion_preferences',
    'shopping_preferences',
    'recommendation_settings',
  ] as const;
  const changed = keys.filter((k) => profile[k] !== saved[k]);
  async function save() {
    if (busy || !changed.length || !profile) return;
    setBusy(true);
    setError('');
    try {
      const result = await api.users.updateStylingProfile(
        Object.fromEntries(changed.map((k) => {
          if (k !== 'recommendation_settings') return [k, profile[k]];
          // Weather can change in the sidebar while this form is open.
          const { comfort_priority, familiar_vs_new, repeat_frequency, variety_preference } = profile[k];
          return [k, { comfort_priority, familiar_vs_new, repeat_frequency, variety_preference }];
        })),
      );
      setSaved(result);
      setProfile(result);
      showToast('Preferences saved. Regenerate your week to apply changes now.', 'success');
    } catch {
      setError('Could not save. Your edits are still here. Try again.');
    } finally {
      setBusy(false);
    }
  }
  const colors = COLOR_PALETTES.map((c) => c.name).concat([
    'Red',
    'Blue',
    'Green',
    'Pink',
    'Purple',
    'Yellow',
    'Orange',
  ]);
  return (
    <form
      className="text-sm text-[#232923] dark:text-[#F5F1E8]"
      onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}
    >
      <fieldset disabled={busy} className="grid gap-4 md:grid-cols-2">
        <section className={card}>
          <h3 className="font-semibold text-base">Lifestyle & occupation</h3>
          <label className="block">
            Occupation
            <select
              className={field}
              value={life.occupation}
              onChange={(e) => update({ lifestyle_occupation: { ...life, occupation: e.target.value } })}
            >
              {OCCUPATION_OPTIONS.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.label}
                </option>
              ))}
            </select>
          </label>
          {life.occupation === 'working_professional' ? (
            <>
              <label className="block">
                Industry
                <input
                  className={field}
                  value={details.industry || ''}
                  onChange={(e) => detail('industry', e.target.value)}
                />
              </label>
              <Select
                title="Work mode"
                value={details.workMode}
                options={['Remote', 'Hybrid', 'In-office']}
                onChange={(v) => detail('workMode', v)}
              />
              <Select
                title="Workplace dress code"
                value={details.dressCode}
                options={codes}
                onChange={(v) => detail('dressCode', v)}
              />
            </>
          ) : (
            (life.occupation === 'student'
              ? ['institution', 'fieldOfStudy', 'campusDress']
              : life.occupation === 'freelancer'
                ? ['field', 'meetingFrequency']
                : ['routineStyle']
            ).map((k) => (
              <label key={k} className="block">
                {label(k.replace(/([A-Z])/g, ' $1'))}
                <input
                  className={field}
                  value={details[k] || ''}
                  onChange={(e) => detail(k, e.target.value)}
                />
              </label>
            ))
          )}
        </section>
        <section className={card}>
          <h3 className="font-semibold text-base">Style & fit</h3>
          <Choices
            title="Personal style"
            options={STYLE_AESTHETICS.map((x) => x.id)}
            values={fashion.styles}
            onChange={(styles) => style({ styles })}
          />
          <Choices
            title="Preferred fits"
            options={['Slim', 'Regular', 'Relaxed', 'Oversized', 'Tailored']}
            values={fashion.fits}
            onChange={(fits) => style({ fits })}
          />
          <Select
            title="Comfort or appearance"
            options={['comfort', 'balanced', 'style']}
            value={fashion.comfort_vs_appearance}
            onChange={(comfort_vs_appearance) => style({ comfort_vs_appearance })}
          />
          <Select
            title="Experimentation"
            options={['simple', 'balanced', 'experimental']}
            value={fashion.simple_vs_experimental}
            onChange={(simple_vs_experimental) => style({ simple_vs_experimental })}
          />
        </section>
        <section className={card + ' md:col-span-2'}>
          <h3 className="font-semibold text-base">Weekly routine</h3>
          <p>Calendar events take priority. Choose a day’s activity to override your profile.</p>
          {days.map((day) => {
            const row = routine.find((r) => r.day.toLowerCase() === day.toLowerCase());
            const change = (patch: Partial<Day>) => {
              const others = routine.filter((r) => r !== row);
              update({
                weekly_routine:
                  patch.activity === ''
                    ? others
                    : [...others, { day, activity: '', dress_code: '', time_range: '', ...row, ...patch }],
              });
            };
            return (
              <fieldset key={day} className="border-t pt-2">
                <legend className="pr-2 font-medium">{day}</legend>
                <div className="grid gap-2 sm:grid-cols-3">
                  <Select
                    title="Activity"
                    options={[
                      '',
                      'Work (Office)',
                      'Work (Home)',
                      'College',
                      'Gym',
                      'Rest',
                      'Outing',
                      'Travel',
                      'Party',
                    ]}
                    value={row?.activity || ''}
                    onChange={(activity) => change({ activity, dress_code: '' })}
                  />
                  {row && (
                    <>
                      <Select
                        title="Dress code"
                        options={['', ...codes]}
                        value={row.dress_code}
                        onChange={(dress_code) => change({ dress_code })}
                      />
                      <label>
                        Time window
                        <input
                          className={field}
                          value={row.time_range || ''}
                          placeholder="09:00 - 18:00"
                          onChange={(e) => change({ time_range: e.target.value })}
                        />
                      </label>
                    </>
                  )}
                </div>
              </fieldset>
            );
          })}
        </section>
        <section className={card}>
          <h3 className="font-semibold text-base">Color preferences</h3>
          <Choices
            title="Preferred"
            options={colors}
            values={fashion.preferred_colors}
            onChange={(v) =>
              style({
                preferred_colors: v,
                disliked_colors: fashion.disliked_colors.filter((x) => !v.includes(x)),
              })
            }
          />
          <Choices
            title="Avoid"
            options={colors}
            values={fashion.disliked_colors}
            onChange={(v) =>
              style({
                disliked_colors: v,
                preferred_colors: fashion.preferred_colors.filter((x) => !v.includes(x)),
              })
            }
          />
        </section>
        <section className={card}>
          <Choices
            title="Regular occasions"
            options={OCCASIONS_LIST}
            values={occasions.regular_occasions}
            onChange={(regular_occasions) =>
              update({ occasion_preferences: { ...occasions, regular_occasions } })
            }
          />
          <Select
            title="Budget"
            options={['budget', 'mid_range', 'premium']}
            value={shopping.budget_tier}
            onChange={(budget_tier) => update({ shopping_preferences: { ...shopping, budget_tier } })}
          />
          <Select
            title="Shopping preferences"
            options={['essentials_first', 'balanced', 'trend_driven']}
            value={shopping.shopping_philosophy}
            onChange={(shopping_philosophy) =>
              update({ shopping_preferences: { ...shopping, shopping_philosophy } })
            }
          />
        </section>
        <section className={card + ' md:col-span-2'}>
          <h3 className="font-semibold text-base">Recommendation preferences</h3>
          <div className="grid gap-3 sm:grid-cols-3">
            <Select
              title="Repeat avoidance"
              options={['strict', 'moderate', 'relaxed']}
              value={settings.repeat_frequency}
              onChange={(repeat_frequency) => tune({ repeat_frequency })}
            />
            <Select
              title="Pairing style"
              options={['familiar', 'balanced', 'novel']}
              value={settings.familiar_vs_new}
              onChange={(familiar_vs_new) => tune({ familiar_vs_new })}
            />
            <Select
              title="Variety"
              options={['low', 'balanced', 'high']}
              value={settings.variety_preference}
              onChange={(variety_preference) => tune({ variety_preference })}
            />
          </div>
          <label className="block">
            Comfort priority · {Math.round(settings.comfort_priority * 100)}%
            <input
              className="w-full accent-[#23483E]"
              type="range"
              min="0"
              max="1"
              step="0.05"
              value={settings.comfort_priority}
              onChange={(e) => tune({ comfort_priority: Number(e.target.value) })}
            />
          </label>
        </section>
      </fieldset>
      <div className="sticky bottom-0 bg-[#F5F1E8] dark:bg-[#171A18] py-3 flex gap-3 items-center flex-wrap">
        {error && (
          <p role="alert" className="text-red-600">
            {error}
          </p>
        )}
        <Button type="submit" disabled={busy || !changed.length} isLoading={busy}>
          Save preferences
        </Button>
        <Button
          type="button"
          variant="ghost"
          disabled={busy || !changed.length}
          onClick={() => {
            setProfile(saved);
            setError('');
          }}
        >
          Discard changes
        </Button>
      </div>
    </form>
  );
}
