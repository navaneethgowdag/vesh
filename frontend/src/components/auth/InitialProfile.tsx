import { useState, type FormEvent } from 'react';
import { useApp } from '../../context/AppContext';
import { api } from '../../services/api';
import { Button } from '../ui/Button';

export function InitialProfile() {
  const { currentUser, refreshData, logout } = useApp();
  const [name, setName] = useState(currentUser?.name || '');
  const [username, setUsername] = useState('');
  const [gender, setGender] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const field =
    'mt-1 block w-full border border-stone-300 dark:border-stone-600 bg-transparent dark:bg-[#171A18] px-3 py-3 rounded';
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (!name.trim()) return setError('Enter your full name.');
    setBusy(true);
    setError('');
    try {
      await api.auth.saveInitialProfile({
        full_name: name.trim(),
        username: username.trim().toLowerCase(),
        gender,
      });
      await refreshData(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save your profile. Please try again.');
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="min-h-screen grid place-items-center bg-[#F5F1E8] dark:bg-[#171A18] text-[#232923] dark:text-[#F5F1E8] p-5">
      <form
        onSubmit={submit}
        className="w-full max-w-md rounded-lg bg-white dark:bg-[#1F2421] border border-stone-200 dark:border-stone-700 p-7 space-y-5"
      >
        <p className="text-xs tracking-widest uppercase">TailorBird · Profile</p>
        <h1 className="font-serif text-3xl">Tell us about yourself</h1>
        <p className="text-sm break-words">Signed in as {currentUser?.email}</p>
        <label className="block">
          Full name
          <input
            className={field}
            required
            autoComplete="name"
            maxLength={100}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <label className="block">
          Username
          <input
            className={field}
            required
            autoComplete="username"
            autoCapitalize="none"
            pattern="[A-Za-z0-9_]{3,50}"
            maxLength={50}
            aria-describedby="username-help"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
          />
          <span id="username-help" className="text-xs">
            Use 3–50 letters, numbers or underscores. Saved in lowercase.
          </span>
        </label>
        <label className="block">
          Gender
          <select className={field} required value={gender} onChange={(e) => setGender(e.target.value)}>
            <option value="">Choose an option</option>
            <option value="female">Female</option>
            <option value="male">Male</option>
            <option value="non-binary">Non-binary</option>
            <option value="prefer-not-to-say">Prefer not to say</option>
          </select>
        </label>
        {error && (
          <p className="text-red-600 dark:text-rose-300" role="alert">
            {error}
          </p>
        )}
        <Button type="submit" disabled={busy} className="w-full">
          {busy ? 'Saving…' : 'Continue to preferences'}
        </Button>
        <button type="button" className="text-sm underline" disabled={busy} onClick={() => void logout()}>
          Use another account
        </button>
      </form>
    </main>
  );
}
