import React, { Suspense, lazy, Component, ErrorInfo, ReactNode } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AppProvider } from './context/AppContext';
import { ThemeProvider } from './context/ThemeContext';
import { ProtectedRoute, PublicOnlyRoute } from './components/auth/ProtectedRoute';
import { LuxuryPageLoader } from './components/ui/LuxuryPageLoader';

// Route-split every page so initial JS only loads the active route
const Landing = lazy(() => import('./pages/Landing').then((m) => ({ default: m.Landing })));
const Login = lazy(() => import('./pages/Login').then((m) => ({ default: m.Login })));
const Signup = lazy(() => import('./pages/Signup').then((m) => ({ default: m.Signup })));
const Home = lazy(() => import('./pages/Home').then((m) => ({ default: m.Home })));
const OAuthCallback = lazy(() => import('./pages/OAuthCallback').then((m) => ({ default: m.OAuthCallback })));
const CreatePassword = lazy(() => import('./pages/CreatePassword').then((m) => ({ default: m.CreatePassword })));
const NotFound = lazy(() => import('./pages/NotFound').then((m) => ({ default: m.NotFound })));

const Wardrobe = lazy(() => import('./pages/Wardrobe').then((m) => ({ default: m.Wardrobe })));
const CreatePost = lazy(() => import('./pages/CreatePost').then((m) => ({ default: m.CreatePost })));
const DailyFit = lazy(() => import('./pages/DailyFit').then((m) => ({ default: m.DailyFit })));

// Code-split auxiliary feature routes (loaded on-demand as separate chunks)
const Onboarding = lazy(() => import('./pages/Onboarding').then((m) => ({ default: m.Onboarding })));
const ClothingDetail = lazy(() => import('./pages/ClothingDetail').then((m) => ({ default: m.ClothingDetail })));
const Notifications = lazy(() => import('./pages/Notifications').then((m) => ({ default: m.Notifications })));
const Profile = lazy(() => import('./pages/Profile').then((m) => ({ default: m.Profile })));
const UserProfile = lazy(() => import('./pages/UserProfile').then((m) => ({ default: m.UserProfile })));
const Settings = lazy(() => import('./pages/Settings').then((m) => ({ default: m.Settings })));
const Calendar = lazy(() => import('./pages/Calendar').then((m) => ({ default: m.Calendar })));
const WeeklyPlanner = lazy(() => import('./pages/WeeklyPlanner').then((m) => ({ default: m.WeeklyPlanner })));
const WardrobeGap = lazy(() => import('./pages/WardrobeGap').then((m) => ({ default: m.WardrobeGap })));
const WardrobeInsights = lazy(() => import('./pages/WardrobeInsights').then((m) => ({ default: m.WardrobeInsights })));
const OccasionVault = lazy(() => import('./pages/OccasionVault').then((m) => ({ default: m.OccasionVault })));
const ModelLearning = lazy(() => import('./pages/ModelLearning').then((m) => ({ default: m.ModelLearning })));
const DiscoverPeople = lazy(() => import('./pages/DiscoverPeople').then((m) => ({ default: m.DiscoverPeople })));

// Admin Console Routes (Restricted ML Ops & Governance)
const AdminProtectedRoute = lazy(() => import('./components/admin/AdminProtectedRoute').then((m) => ({ default: m.AdminProtectedRoute })));
const AdminLayout = lazy(() => import('./components/admin/AdminLayout').then((m) => ({ default: m.AdminLayout })));
const AdminLogin = lazy(() => import('./pages/admin/AdminLogin').then((m) => ({ default: m.AdminLogin })));
const AdminOverview = lazy(() => import('./pages/admin/AdminOverview').then((m) => ({ default: m.AdminOverview })));
const AdminClothingModel = lazy(() => import('./pages/admin/AdminClothingModel').then((m) => ({ default: m.AdminClothingModel })));
const AdminRecommendationModel = lazy(() => import('./pages/admin/AdminRecommendationModel').then((m) => ({ default: m.AdminRecommendationModel })));
const AdminTrainingHistory = lazy(() => import('./pages/admin/AdminTrainingHistory').then((m) => ({ default: m.AdminTrainingHistory })));
const AdminSettings = lazy(() => import('./pages/admin/AdminSettings').then((m) => ({ default: m.AdminSettings })));

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
  errorMessage: string;
}

class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  constructor(props: ErrorBoundaryProps) {
    super(props);
    this.state = { hasError: false, errorMessage: '' };
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { hasError: true, errorMessage: error?.message || 'An unexpected error occurred.' };
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error('[TailorBird:ErrorBoundary] Caught error:', error, errorInfo);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen bg-sand-50 dark:bg-charcoal-950 flex flex-col items-center justify-center p-6 text-center">
          <div className="w-16 h-16 rounded-full bg-rose-100 dark:bg-rose-900/40 text-rose-600 dark:text-rose-400 flex items-center justify-center mb-4">
            <span className="text-2xl">⚠️</span>
          </div>
          <h2 className="text-xl font-bold text-zinc-900 dark:text-zinc-100 mb-2">
            Something went wrong
          </h2>
          <p className="text-sm text-zinc-600 dark:text-zinc-400 max-w-sm mb-6">
            {this.state.errorMessage}
          </p>
          <button
            onClick={() => {
              this.setState({ hasError: false, errorMessage: '' });
              window.location.reload();
            }}
            className="px-5 py-2.5 rounded-md bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900 font-semibold text-xs tracking-wider uppercase transition-opacity hover:opacity-90 active:scale-95"
          >
            Reload Page
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}

export const App: React.FC = () => {
  return (
    <ThemeProvider>
      <AppProvider>
        <ErrorBoundary>
          <BrowserRouter>
            <Suspense fallback={<LuxuryPageLoader />}>
              <Routes>
                {/* Public landing */}
                <Route path="/" element={<Landing />} />

                {/* Auth routes (redirects to /home if already logged in) */}
                <Route path="/auth/callback" element={<OAuthCallback />} />
                <Route
                  path="/create-password"
                  element={
                    <ProtectedRoute>
                      <CreatePassword />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/login"
                  element={
                    <PublicOnlyRoute>
                      <Login />
                    </PublicOnlyRoute>
                  }
                />
                <Route
                  path="/signup"
                  element={
                    <PublicOnlyRoute>
                      <Signup />
                    </PublicOnlyRoute>
                  }
                />

                {/* Core Protected Application Routes */}
                <Route
                  path="/home"
                  element={
                    <ProtectedRoute>
                      <Home />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/wardrobe"
                  element={
                    <ProtectedRoute>
                      <Wardrobe />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/create"
                  element={
                    <ProtectedRoute>
                      <CreatePost />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/explore"
                  element={<Navigate to="/discover" replace />}
                />
                <Route
                  path="/search"
                  element={<Navigate to="/discover" replace />}
                />
                <Route
                  path="/discover"
                  element={
                    <ProtectedRoute>
                      <DiscoverPeople />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/daily-fit"
                  element={
                    <ProtectedRoute>
                      <DailyFit />
                    </ProtectedRoute>
                  }
                />

                {/* Auxiliary Feature Routes (Code-Split) */}
                <Route
                  path="/onboarding"
                  element={
                    <ProtectedRoute>
                      <Onboarding />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/calendar"
                  element={
                    <ProtectedRoute>
                      <Calendar />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/planner"
                  element={
                    <ProtectedRoute>
                      <WeeklyPlanner />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/wardrobe/gap-analysis"
                  element={
                    <ProtectedRoute>
                      <WardrobeGap />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/vault"
                  element={
                    <ProtectedRoute>
                      <OccasionVault />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/moments"
                  element={<Navigate to="/home" replace />}
                />
                <Route
                  path="/wardrobe/vault"
                  element={<Navigate to="/vault" replace />}
                />
                <Route
                  path="/wardrobe-gap"
                  element={
                    <ProtectedRoute>
                      <WardrobeGap />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/insights"
                  element={
                    <ProtectedRoute>
                      <WardrobeInsights />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/model-learning"
                  element={
                    <ProtectedRoute>
                      <ModelLearning />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/communities/:slug"
                  element={<Navigate to="/home" replace />}
                />
                <Route
                  path="/community/:slug"
                  element={<Navigate to="/home" replace />}
                />
                <Route
                  path="/inbox"
                  element={<Navigate to="/home" replace />}
                />
                <Route
                  path="/wardrobe/:id"
                  element={
                    <ProtectedRoute>
                      <ClothingDetail />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/saved"
                  element={<Navigate to="/daily-fit?tab=saved" replace />}
                />
                <Route
                  path="/notifications"
                  element={
                    <ProtectedRoute>
                      <Notifications />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/profile"
                  element={
                    <ProtectedRoute>
                      <Profile />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/profile/:username"
                  element={
                    <ProtectedRoute>
                      <UserProfile />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/settings"
                  element={
                    <ProtectedRoute>
                      <Settings />
                    </ProtectedRoute>
                  }
                />

                {/* Admin Authentication & Governance Routes */}
                <Route path="/admin/login" element={<AdminLogin />} />
                <Route
                  path="/admin"
                  element={
                    <AdminProtectedRoute>
                      <AdminLayout />
                    </AdminProtectedRoute>
                  }
                >
                  <Route index element={<Navigate to="/admin/overview" replace />} />
                  <Route path="overview" element={<AdminOverview />} />
                  <Route path="clothing-model" element={<AdminClothingModel />} />
                  <Route path="recommendation-model" element={<AdminRecommendationModel />} />
                  <Route path="training-history" element={<AdminTrainingHistory />} />
                  <Route path="settings" element={<AdminSettings />} />
                  <Route path="*" element={<Navigate to="/admin/overview" replace />} />
                </Route>

                {/* Catch-all 404 Page */}
                <Route path="*" element={<NotFound />} />
              </Routes>
            </Suspense>
          </BrowserRouter>
        </ErrorBoundary>
      </AppProvider>
    </ThemeProvider>
  );
};

export default App;
