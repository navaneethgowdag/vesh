import { useState } from 'react';

export function AttributeSelect({
  label,
  value,
  options,
  onChange,
  className,
}: {
  label: string;
  value: string;
  options: readonly string[];
  onChange: (value: string) => void;
  className: string;
}) {
  const [custom, setCustom] = useState(false);
  const choices = [...new Set([...options, value].filter(Boolean))];
  return (
    <>
      <select
        className={className}
        aria-label={label === 'article' ? 'Clothing type' : label}
        value={custom ? '__custom__' : value}
        onChange={(event) => {
          const next = event.target.value;
          setCustom(next === '__custom__');
          if (next !== '__custom__') onChange(next);
        }}
      >
        <option value="">Choose {label === 'article' ? 'clothing type' : label}</option>
        {choices.map((choice) => (
          <option key={choice} value={choice}>
            {choice}
          </option>
        ))}
        <option value="__custom__">Enter custom {label}…</option>
      </select>
      {custom && (
        <input
          aria-label={'Custom ' + label}
          className={className}
          autoFocus
          maxLength={50}
          value={value}
          onFocus={(e) => e.target.select()}
          onChange={(e) => onChange(e.target.value)}
        />
      )}
    </>
  );
}
