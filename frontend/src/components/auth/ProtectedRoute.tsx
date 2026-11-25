import React from 'react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useApp } from '../../context/AppContext';
import { LuxuryPageLoader } from '../ui/LuxuryPageLoader';

export const ONBOARDING_SESSION_KEY = 'tailorbird_onboarding_session';

interface ProtectedRouteProps {
  children?: React.ReactNode;
}

function isNewAccountOnboardingActive(onboardingCompleted?: boolean): boolean {
  if (onboardingCompleted === true) return false;
  try {
    return sessionStorage.getItem(ONBOARDING_SESSION_KEY) === 'true';
  } catch {
    return false;
  }
}

export const ProtectedRoute: React.FC<ProtectedRouteProps> = ({ children }) => {
  const { isAuthenticated, isBootstrapping, currentUser } = useApp();
  const location = useLocation();

  if (isBootstrapping) {
    return <LuxuryPageLoader />;
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  const onboardingActive = isNewAccountOnboardingActive(currentUser?.onboarding_completed);

  // Onboarding is strictly scoped to newly created accounts only.
  if (onboardingActive && location.pathname !== '/onboarding') {
    return <Navigate to="/onboarding" replace />;
  }

  if (!onboardingActive && location.pathname === '/onboarding') {
    return <Navigate to="/home" replace />;
  }

  return children ? <>{children}</> : <Outlet />;
};

export const PublicOnlyRoute: React.FC<ProtectedRouteProps> = ({ children }) => {
  const { isAuthenticated, isBootstrapping, currentUser } = useApp();

  if (isBootstrapping) {
    return <LuxuryPageLoader />;
  }

  if (isAuthenticated) {
    const dest = isNewAccountOnboardingActive(currentUser?.onboarding_completed)
      ? '/onboarding'
      : '/home';
    return <Navigate to={dest} replace />;
  }

  return children ? <>{children}</> : <Outlet />;
};
