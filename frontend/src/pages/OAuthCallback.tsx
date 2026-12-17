import React, { useEffect, useState, useRef } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useApp } from '../context/AppContext';
import { api, apiCache, tokenStorage } from '../services/api';
import { clearSignedUrlCache } from '../utils/mediaDelivery';
import { WardrobeLoader } from '../components/ui/LuxuryPageLoader';

export const OAuthCallback: React.FC = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { refreshData, showToast } = useApp();
  const [statusMessage, setStatusMessage] = useState('Verifying your Google authentication...');
  const hasExchangedRef = useRef(false);

  useEffect(() => {
    if (hasExchangedRef.current) return;
    hasExchangedRef.current = true;

    const ticket = searchParams.get('ticket');
    const destination = searchParams.get('destination') || '/daily-fit';

    if (!ticket) {
      navigate('/login?error=missing_ticket&message=Authentication+ticket+missing.+Please+try+again.', {
        replace: true,
      });
      return;
    }

    const completeAuth = async () => {
      try {
        // Clear any previous user session/cache before exchanging new Google OAuth ticket
        tokenStorage.clear();
        apiCache.clear();
        clearSignedUrlCache();

        setStatusMessage('Exchanging secure authentication credentials...');
        const res = await api.auth.exchangeGoogleTicket(ticket);

        const isNewAccount = Boolean(res.is_new_user);
        try {
          if (isNewAccount) {
            sessionStorage.setItem('tailorbird_onboarding_session', 'true');
          } else {
            sessionStorage.removeItem('tailorbird_onboarding_session');
          }
        } catch {}

        setStatusMessage('Loading your capsule wardrobe...');
        await refreshData(true);

        showToast('Welcome to TailorBird! Signed in with Google.', 'success');
        const target = isNewAccount
          ? '/create-password'
          : (res.destination && res.destination !== '/onboarding' ? res.destination : (destination !== '/onboarding' ? destination : '/daily-fit'));
        navigate(target, { replace: true });
      } catch (err: any) {
        const errorMsg = encodeURIComponent(
          err?.message || 'Google authentication failed or expired. Please sign in again.'
        );
        navigate(`/login?error=exchange_failed&message=${errorMsg}`, { replace: true });
      }
    };

    completeAuth();
  }, [navigate, searchParams, refreshData, showToast]);

  return (
    <WardrobeLoader
      fullScreen
      title="Signing you in"
      subtitle={statusMessage}
    />
  );
};
