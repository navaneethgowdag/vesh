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

  const needsPasswordSetup = currentUser?.has_password === false;
  if (needsPasswordSetup && location.pathname !== '/create-password') {
    return <Navigate to="/create-password" replace />;
  }

  const onboardingActive =
    !!currentUser?.setup_stage || isNewAccountOnboardingActive(currentUser?.onboarding_completed);

  if (!needsPasswordSetup && location.pathname === '/create-password') {
    return <Navigate to={onboardingActive ? '/onboarding' : '/daily-fit'} replace />;
  }

  // Onboarding is strictly scoped to newly created accounts only.
  if (!needsPasswordSetup && onboardingActive && location.pathname !== '/onboarding') {
    return <Navigate to="/onboarding" replace />;
  }

  if (!needsPasswordSetup && !onboardingActive && location.pathname === '/onboarding') {
    return <Navigate to="/daily-fit" replace />;
  }

  return children ? <>{children}</> : <Outlet />;
};

export const PublicOnlyRoute: React.FC<ProtectedRouteProps> = ({ children }) => {
  const { isAuthenticated, isBootstrapping, currentUser } = useApp();

  if (isBootstrapping) {
    return <LuxuryPageLoader />;
  }

  if (isAuthenticated) {
    if (currentUser?.has_password === false) {
      return <Navigate to="/create-password" replace />;
    }
    const dest =
      !!currentUser?.setup_stage || isNewAccountOnboardingActive(currentUser?.onboarding_completed)
        ? '/onboarding'
        : '/daily-fit';
    return <Navigate to={dest} replace />;
  }

  return children ? <>{children}</> : <Outlet />;
};
