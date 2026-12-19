// Planner API keys are calendar dates in the user's time zone.
export function localDateKey(date = new Date()): string {
  return [
    date.getFullYear(),
    String(date.getMonth() + 1).padStart(2, '0'),
    String(date.getDate()).padStart(2, '0'),
  ].join('-');
}

export function shiftDate(key: string, days: number) {
  const date = new Date(key + 'T12:00:00');
  date.setDate(date.getDate() + days);
  return localDateKey(date);
}

export function mondayKey(date = new Date()) {
  return shiftDate(localDateKey(date), -((date.getDay() + 6) % 7));
}

export function weekRange(key: string, locale?: string) {
  const start = new Date(key + 'T12:00:00');
  const end = new Date(shiftDate(key, 6) + 'T12:00:00');
  const opts: Intl.DateTimeFormatOptions = { month: 'short', day: 'numeric', year: 'numeric' };
  return (
    start.toLocaleDateString(locale, {
      ...opts,
      year: start.getFullYear() === end.getFullYear() ? undefined : 'numeric',
    }) +
    ' – ' +
    end.toLocaleDateString(locale, opts)
  );
}
