import React, { useState, useEffect, useRef } from 'react';
import { CloudSun, ChevronDown, Navigation, Search, X, CloudRain, SunMedium } from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { weatherService } from '../../services/weather';
import { AtelierSpinner } from './LuxuryPageLoader';

interface CitySuggestion {
  name: string;
  admin1?: string;
  country?: string;
  label: string;
  latitude: number;
  longitude: number;
}

interface WeatherCardProps {
  compact?: boolean;
}

export const WeatherCard: React.FC<WeatherCardProps> = ({ compact = false }) => {
  const {
    weather,
    weatherDisabled,
    weatherStatus,
    selectedCity,
    setSelectedCity,
    isLiveLocation,
    toggleLiveLocation,
    isWeatherLoading,
    weatherError,
    requestWeather,
  } = useApp();

  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [searchCityInput, setSearchCityInput] = useState('');
  const [cityResults, setCityResults] = useState<CitySuggestion[]>([]);
  const [isSearchingCities, setIsSearchingCities] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const q = searchCityInput.trim();
    if (q.length < 2) {
      setCityResults([]);
      setIsSearchingCities(false);
      return;
    }
    let cancelled = false;
    setIsSearchingCities(true);
    const timer = setTimeout(async () => {
      try {
        const res = await weatherService.searchCities(q, 6);
        if (!cancelled) setCityResults(res);
      } catch {
        if (!cancelled) setCityResults([]);
      } finally {
        if (!cancelled) setIsSearchingCities(false);
      }
    }, 250);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [searchCityInput]);

  const active = weatherStatus === 'available' && Number.isFinite(weather.temp);
  const failed = !active && !isWeatherLoading && weatherStatus !== 'idle';
  const Icon = /rain/i.test(weather.condition)
    ? CloudRain
    : /sun/i.test(weather.condition)
      ? SunMedium
      : CloudSun;
  const choose = (city: string) => {
    if (!city.trim()) return;
    setSelectedCity(city.trim());
    dialog.current?.close();
  };
  const off = () => {
    void toggleLiveLocation(false);
    dialog.current?.close();
  };
  return (
    <div className={'weather-panel font-sans text-sm ' + (compact ? 'max-w-full' : 'w-full')}>
      <div className="flex items-center gap-2">
        <button
          type="button"
          aria-haspopup="dialog"
          aria-expanded={dropdownOpen}
          onClick={() => {
            setDropdownOpen(true);
            dialog.current?.showModal();
          }}
          className="flex items-center gap-2 min-w-0 flex-1 text-left font-semibold min-h-10"
        >
          {isWeatherLoading ? (
            <AtelierSpinner />
          ) : (
            <Icon size={18} className="shrink-0 text-[#C96C4B] dark:text-[#EBD386]" />
          )}
          <span className="truncate">
            {isWeatherLoading
              ? 'Checking weather…'
              : active
                ? Math.round(weather.temp) + '°C · ' + (weather.city || weather.condition)
                : failed
                  ? 'Weather unavailable'
                  : weatherDisabled
                    ? 'Weather off'
                    : 'Set up weather'}
          </span>
          <ChevronDown size={15} className="shrink-0 ml-auto" />
        </button>
        {(active || failed || isWeatherLoading) && (
          <button
            type="button"
            onClick={off}
            aria-label="Turn weather off"
            className="border-l border-[var(--color-border)] pl-3 text-xs font-semibold min-h-8 hover:underline"
          >
            {isWeatherLoading ? 'Cancel' : 'Turn off'}
          </button>
        )}
      </div>
      {!compact && active && (
        <div className="border-t border-[var(--color-border)] py-3 space-y-1">
          <p className="font-medium">
            {weather.condition}
            {Number.isFinite(weather.feelsLike) && ' · Feels like ' + Math.round(weather.feelsLike) + '°C'}
          </p>
          <p className="text-xs text-[var(--color-secondary)]">
            {isLiveLocation ? 'Live location' : 'Selected city'}
            {Number.isFinite(weather.humidity) && ' · Humidity ' + weather.humidity + '%'}
            {Number.isFinite(weather.windSpeed) && ' · Wind ' + weather.windSpeed + ' km/h'}
          </p>
          {weather.summary && <p className="text-xs leading-relaxed">{weather.summary}</p>}
        </div>
      )}
      <dialog
        ref={dialog}
        aria-label="Weather preferences"
        className="weather-sheet font-sans text-sm"
        onClose={() => {
          setDropdownOpen(false);
          setSearchCityInput('');
        }}
      >
        <div className="flex items-center justify-between mb-2">
          <h2 className="text-xl font-semibold">Local weather</h2>
          <button type="button" className="p-2" aria-label="Close" onClick={() => dialog.current?.close()}>
            <X size={18} />
          </button>
        </div>
        <p className="text-[var(--color-secondary)] mb-4 leading-relaxed">
          {failed
            ? weatherError || 'Choose a city or try again.'
            : 'Use a forecast for new outfits. Your saved looks stay the same.'}
        </p>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            choose(searchCityInput);
          }}
        >
          <label className="block font-semibold">
            City
            <span className="flex items-center mt-1 gap-2 border border-[var(--color-border)] p-2 rounded focus-within:border-[var(--color-accent)]">
              <Search size={16} />
              <input
                className="bg-transparent outline-none w-full font-normal"
                type="search"
                maxLength={120}
                placeholder="Search for a city"
                value={searchCityInput}
                onChange={(e) => setSearchCityInput(e.target.value)}
              />
              {isSearchingCities && <AtelierSpinner />}
            </span>
          </label>
          <div className="max-h-40 overflow-auto">
            {cityResults.map((city, i) => (
              <button
                type="button"
                key={i}
                onClick={() => choose(city.name)}
                className="block text-left w-full py-2 px-1 hover:bg-[var(--color-secondary-bg)]"
              >
                {city.label || city.name}
              </button>
            ))}
          </div>
          {(searchCityInput.trim() || selectedCity) && (
            <button
              type="button"
              onClick={() => choose(searchCityInput.trim() || selectedCity)}
              className="w-full mt-3 p-3 bg-[#23483E] text-white rounded font-semibold break-words"
            >
              Use {searchCityInput.trim() || selectedCity}
            </button>
          )}
        </form>
        <button
          type="button"
          onClick={() => {
            void requestWeather({ useGps: true });
            dialog.current?.close();
          }}
          className="w-full flex items-center justify-center gap-2 border border-[var(--color-border)] rounded mt-3 p-3 font-semibold"
        >
          <Navigation size={16} />
          Use current location
        </button>
        {(active || failed) && (
          <button type="button" onClick={off} className="w-full mt-3 p-2 underline">
            Turn weather off
          </button>
        )}
      </dialog>
    </div>
  );
};
