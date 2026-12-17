import React, { useState } from 'react';
import { NavLink, Outlet, useNavigate, useLocation } from 'react-router-dom';
import {
  LayoutDashboard,
  Brain,
  Sliders,
  Clock,
  Settings,
  LogOut,
  Shield,
  Activity,
  Layers,
  ChevronRight,
  Menu,
  X,
} from 'lucide-react';
import { api, adminTokenStorage } from '../../services/api';
import { TailorBirdMark } from '../brand/TailorBirdLogo';

export const AdminLayout: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);

  const handleLogout = async () => {
    try {
      setIsLoggingOut(true);
      await api.admin.logout();
    } catch (e) {
      console.warn('Admin logout API returned error', e);
    } finally {
      adminTokenStorage.clear();
      setIsLoggingOut(false);
      navigate('/admin/login', { replace: true });
    }
  };

  const navItems = [
    {
      to: '/admin/overview',
      label: 'Overview',
      icon: LayoutDashboard,
      badge: 'Live',
    },
    {
      to: '/admin/clothing-model',
      label: 'Clothing Classifier',
      icon: Brain,
      badge: '9 Heads',
    },
    {
      to: '/admin/recommendation-model',
      label: 'Recommendation ML',
      icon: Sliders,
      badge: '42 Features',
    },
    {
      to: '/admin/training-history',
      label: 'Training History',
      icon: Clock,
      badge: null,
    },
    {
      to: '/admin/settings',
      label: 'Admin Settings',
      icon: Settings,
      badge: null,
    },
  ];

  return (
    <div className="min-h-screen bg-[#161218] text-[#F2EFE9] flex flex-col md:flex-row antialiased selection:bg-[#713D46] selection:text-white">
      {/* Mobile Top Bar */}
      <header className="md:hidden flex items-center justify-between px-4 py-3 bg-[#201E1B] border-b border-[#302E29] sticky top-0 z-50">
        <div className="flex items-center gap-2.5">
          <TailorBirdMark size={30} variant="dark" />
          <div>
            <div className="text-sm font-sans font-bold tracking-tight text-white">TailorBird</div>
            <div className="text-[10px] tracking-wider uppercase text-[#B3747D] font-sans font-medium">Admin Console</div>
          </div>
        </div>
        <button
          onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
          className="p-2 rounded-[2px] bg-[#222321] text-[#B3747D] hover:text-white focus:outline-none cursor-pointer"
          aria-label="Toggle Navigation"
        >
          {mobileMenuOpen ? <X size={20} /> : <Menu size={20} />}
        </button>
      </header>

      {/* Sidebar Navigation */}
      <aside
        className={`fixed md:sticky top-0 left-0 h-screen w-72 bg-[#201E1B] border-r border-[#302E29] flex flex-col justify-between z-40 transition-transform duration-200 ease-in-out md:translate-x-0 ${
          mobileMenuOpen ? 'translate-x-0' : '-translate-x-full md:translate-x-0'
        }`}
      >
        <div className="p-5 flex flex-col gap-6">
          {/* Logo & Console Title */}
          <div className="flex items-center gap-3">
            <TailorBirdMark size={38} variant="dark" />
            <div>
              <div className="text-base font-sans font-bold tracking-tight text-white flex items-center gap-1.5">
                TailorBird
                <span className="text-[9px] font-sans font-semibold px-1.5 py-0.2 rounded-[2px] bg-[#713D46]/20 text-[#B3747D] border border-[#713D46]/30">
                  ADMIN
                </span>
              </div>
              <div className="text-xs text-[#73736D] font-sans">Model Operations</div>
            </div>
          </div>

          {/* System Status Pill */}
          <div className="px-3 py-2 rounded-[2px] bg-[#201E1B] border border-[#302E29] flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="relative flex h-2 w-2">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
                <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500"></span>
              </span>
              <span className="text-xs font-sans text-[#F2EFE9]">Cluster: Active</span>
            </div>
            <span className="text-[10px] font-sans text-emerald-300 bg-emerald-950/60 px-1.5 py-0.5 rounded-[2px] border border-emerald-800/50">
              Dual AI Loaded
            </span>
          </div>

          {/* Navigation Items */}
          <nav className="flex flex-col gap-1.5">
            <div className="text-[10px] font-sans font-semibold uppercase tracking-[0.16em] text-[#73736D] px-3 py-1">
              Model Management
            </div>
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive =
                location.pathname === item.to ||
                (item.to === '/admin/overview' && location.pathname === '/admin');

              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  onClick={() => setMobileMenuOpen(false)}
                  className={`flex items-center justify-between px-3.5 py-2.5 rounded-[2px] text-xs font-sans uppercase tracking-[0.12em] transition-all ${
                    isActive
                      ? 'bg-[#222321] text-[#F2EFE9] border border-[#713D46]/60 shadow-xs'
                      : 'text-[#73736D] hover:text-[#F2EFE9] hover:bg-[#201E1B]'
                  }`}
                >
                  <div className="flex items-center gap-3">
                    <Icon size={16} className={isActive ? 'text-[#B3747D]' : 'text-[#73736D]'} />
                    <span>{item.label}</span>
                  </div>
                  {item.badge && (
                    <span
                      className={`text-[9px] font-sans px-1.5 py-0.2 rounded-[2px] ${
                        isActive
                          ? 'bg-[#713D46]/30 text-[#B3747D] border border-[#713D46]/40'
                          : 'bg-[#161218] text-[#73736D]'
                      }`}
                    >
                      {item.badge}
                    </span>
                  )}
                </NavLink>
              );
            })}
          </nav>
        </div>

        {/* Footer: Admin Profile & Logout */}
        <div className="p-4 border-t border-[#302E29] bg-[#161218] flex flex-col gap-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-[2px] bg-[#201E1B] border border-[#302E29] flex items-center justify-center font-sans text-xs font-bold text-[#B3747D]">
                <Shield size={14} className="text-[#B3747D]" />
              </div>
              <div className="text-left">
                <div className="text-xs font-semibold text-[#F2EFE9]">Administrator</div>
                <div className="text-[10px] text-[#73736D] font-sans">admin@tailorbird</div>
              </div>
            </div>
            <button
              onClick={handleLogout}
              disabled={isLoggingOut}
              title="Sign out of Admin Console"
              className="p-2 rounded-[2px] bg-[#201E1B] hover:bg-[#713D46]/30 hover:text-rose-300 text-[#73736D] border border-[#302E29] hover:border-[#713D46]/50 transition-colors cursor-pointer"
            >
              <LogOut size={16} />
            </button>
          </div>

          <div className="text-[10px] text-center text-[#73736D] font-sans">
            TailorBird Production AI v1.0.0
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <main className="flex-1 min-w-0 bg-[#161218] overflow-y-auto">
        <div className="p-4 sm:p-6 lg:p-8 max-w-7xl mx-auto">
          <Outlet />
        </div>
      </main>
    </div>
  );
};
