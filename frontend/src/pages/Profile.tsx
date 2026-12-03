import React, { useState, useEffect, useCallback, lazy, Suspense } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Settings,
  Sliders,
  Grid,
  Bookmark,
  FolderHeart,
  MapPin,
  Calendar,
  Clock,
  Trash2,
  Heart,
  PieChart as PieIcon,
  Plus,
  Lock,
  ShieldCheck,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { AtelierSpinner } from '../components/ui/LuxuryPageLoader';
import { Avatar } from '../components/ui/Avatar';
import { Button } from '../components/ui/Button';
import { PostCard } from '../components/feed/PostCard';
import { StylingProfileManager } from '../components/profile/StylingProfileManager';
import { PullToRefresh } from '../components/ui/PullToRefresh';
import { useApp, useCurrentUser } from '../context/AppContext';
import { api } from '../services/api';
import { OutfitMoment, Post } from '../types';
import { resolveImageUrl, FALLBACK_POST_IMAGE } from '../utils/imageUrl';

const EditProfileModal = lazy(() =>
  import('../components/profile/EditProfileModal').then((m) => ({ default: m.EditProfileModal }))
);
const UserListModal = lazy(() =>
  import('../components/social/UserListModal').then((m) => ({ default: m.UserListModal }))
);
const AddMomentModal = lazy(() =>
  import('../components/feed/AddMomentModal').then((m) => ({ default: m.AddMomentModal }))
);
const MomentViewerModal = lazy(() =>
  import('../components/feed/MomentViewerModal').then((m) => ({ default: m.MomentViewerModal }))
);

export const Profile: React.FC = () => {
  const { posts, wardrobe, collections, showToast, refreshData } = useApp();
  const currentUser = useCurrentUser();
  const navigate = useNavigate();

  const [activeTab, setActiveTab] = useState<'Styling' | 'Posts' | 'Moments' | 'Saved' | 'Collections'>('Styling');
  const [isEditProfileOpen, setIsEditProfileOpen] = useState(false);
  const [userListModalOpen, setUserListModalOpen] = useState(false);
  const [userListInitialTab, setUserListInitialTab] = useState<'followers' | 'following'>('followers');

  // Posts and Moments state
  const [myPosts, setMyPosts] = useState<Post[]>([]);
  const [isLoadingPosts, setIsLoadingPosts] = useState(true);
  const [myMoments, setMyMoments] = useState<OutfitMoment[]>([]);
  const [isLoadingMoments, setIsLoadingMoments] = useState(false);
  const [isAddMomentOpen, setIsAddMomentOpen] = useState(false);
  const [viewerOpen, setViewerOpen] = useState(false);
  const [activeMomentIndex, setActiveMomentIndex] = useState(0);
  const [hoveredCatIndex, setHoveredCatIndex] = useState<number | null>(null);

  const formatStatCount = (count: number) => {
    if (count >= 1000000) return `${(count / 1000000).toFixed(1)}M`;
    if (count >= 10000) return `${(count / 1000).toFixed(1)}k`;
    return count.toLocaleString();
  };

  const openFollowersModal = () => {
    setUserListInitialTab('followers');
    setUserListModalOpen(true);
  };

  const openFollowingModal = () => {
    setUserListInitialTab('following');
    setUserListModalOpen(true);
  };

  // Fetch the authenticated user's published posts
  const loadMyPosts = useCallback(async () => {
    if (!currentUser?.id) return;
    setIsLoadingPosts(true);
    try {
      const fetched = await api.posts.listByUser(currentUser.id, 50);
      setMyPosts(fetched);
    } catch (err) {
      console.warn('Failed to load user posts, falling back to context:', err);
      setMyPosts(posts.filter((p) => p.user && p.user.id === currentUser.id));
    } finally {
      setIsLoadingPosts(false);
    }
  }, [currentUser?.id, posts]);

  // Fetch the authenticated user's active 24h moments (/moments/me)
  const loadMyMoments = useCallback(async () => {
    setIsLoadingMoments(true);
    try {
      const moments = await api.moments.listMine();
      setMyMoments(moments);
    } catch (err) {
      console.warn('Failed to load user moments:', err);
      setMyMoments([]);
    } finally {
      setIsLoadingMoments(false);
    }
  }, []);

  useEffect(() => {
    loadMyPosts();
    loadMyMoments();
  }, [loadMyPosts, loadMyMoments]);

  const handleDeleteMoment = async (id: string) => {
    try {
      await api.moments.delete(id);
      setMyMoments((prev) => prev.filter((m) => m.id !== id));
      showToast('Outfit moment removed', 'success');
    } catch {
      showToast('Failed to delete moment', 'info');
    }
  };

  const handleDeletePost = (deletedId: string) => {
    setMyPosts((prev) => prev.filter((p) => p.id !== deletedId));
  };

  const formatTimeRemaining = (seconds: number) => {
    if (!seconds || seconds <= 0) return 'Expiring soon';
    const hours = Math.floor(seconds / 3600);
    const mins = Math.floor((seconds % 3600) / 60);
    if (hours > 0) return `${hours}h ${mins}m left`;
    return `${mins}m left`;
  };

  // Wardrobe distribution data
  const categoryData = [
    { name: 'Tops', value: wardrobe.filter((i) => i.category === 'Tops').length, color: '#29202B' },
    { name: 'Bottoms', value: wardrobe.filter((i) => i.category === 'Bottoms').length, color: '#743C49' },
    { name: 'Outerwear', value: wardrobe.filter((i) => i.category === 'Outerwear').length, color: '#B49B82' },
    { name: 'Shoes', value: wardrobe.filter((i) => i.category === 'Shoes').length, color: '#6D7068' },
    { name: 'Accessories', value: wardrobe.filter((i) => i.category === 'Accessories' || i.category === 'Bags').length, color: '#D5A6A0' },
  ].filter((d) => d.value > 0);

  const handleRefresh = async () => {
    await Promise.allSettled([
      refreshData(),
      loadMyPosts(),
      loadMyMoments(),
    ]);
  };

  const savedPosts = posts.filter((p) => p.isSaved);

  return (
    <AppShell>
      <PullToRefresh onRefresh={handleRefresh}>
        {/* Profile Header Card */}
        <div className="bg-white dark:bg-[#1F1922] rounded-[3px] border border-[#DCD4CC] dark:border-[#392F3E] p-6 sm:p-8 mb-8 transition-colors shadow-xs">
          <div className="flex flex-col sm:flex-row items-center sm:items-start gap-6 sm:gap-8">
            <Avatar
              src={currentUser.avatar}
              alt={currentUser.name}
              size="2xl"
              isVerified={currentUser.isVerified}
            />

            <div className="flex-1 text-center sm:text-left min-w-0">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-2">
                <div>
                  <h1 className="text-3xl sm:text-4xl font-serif font-normal text-[#29202B] dark:text-[#F3EEE8] tracking-tight">
                    {currentUser.name}
                  </h1>
                  <p className="text-xs font-mono text-[#777078] dark:text-[#D5A6A0]">@{currentUser.username}</p>
                </div>

                <div className="flex items-center justify-center sm:justify-end gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => navigate('/settings')}
                    icon={<Settings className="w-4 h-4" />}
                    className="rounded-[2px] border-[#DCD4CC] dark:border-[#392F3E] uppercase tracking-[0.1em] text-xs"
                  >
                    Preferences
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => setIsEditProfileOpen(true)}
                    className="rounded-[2px] border-[#DCD4CC] dark:border-[#392F3E] uppercase tracking-[0.1em] text-xs"
                  >
                    Edit Profile
                  </Button>
                </div>
              </div>

              {currentUser.bio && (
                <p className="text-sm text-[#29202B] dark:text-[#F3EEE8] max-w-xl leading-relaxed mb-4 font-sans">
                  {currentUser.bio}
                </p>
              )}

              <div className="flex flex-wrap items-center justify-center sm:justify-start gap-3 sm:gap-4 text-xs text-[#777078] dark:text-[#DCD4CC] mb-5">
                {currentUser.location && (
                  <span className="flex items-center gap-1.5">
                    <MapPin className="w-3.5 h-3.5 text-[#743C49]" />
                    {currentUser.location}
                  </span>
                )}
                <span className="flex items-center gap-1.5 font-mono">
                  <Calendar className="w-3.5 h-3.5 text-[#743C49]" />
                  {currentUser.joinedDate}
                </span>
                {currentUser.gender && currentUser.gender !== 'prefer-not-to-say' && (
                  <span className="garment-tag text-[#743C49] dark:text-[#D5A6A0]">
                    {currentUser.gender}
                  </span>
                )}
              </div>

              {/* Social Stats Row (mobile-safe 4-column grid) */}
              <div className="grid grid-cols-4 sm:flex sm:items-center gap-2 sm:gap-8 pt-4 border-t border-[#DCD4CC] dark:border-[#392F3E]">
                <button
                  type="button"
                  onClick={() => setActiveTab('Posts')}
                  className="text-center sm:text-left group cursor-pointer focus:outline-none min-h-[44px]"
                >
                  <span className="text-2xl sm:text-3xl font-light font-serif text-[#29202B] dark:text-[#F3EEE8] block group-hover:text-[#743C49] transition-colors">
                    {myPosts.length}
                  </span>
                  <span className="text-[9px] sm:text-[10px] text-[#777078] dark:text-[#D5A6A0] uppercase tracking-[0.12em] font-medium">Posts</span>
                </button>

                <button
                  type="button"
                  onClick={openFollowersModal}
                  className="text-center sm:text-left group cursor-pointer focus:outline-none min-h-[44px]"
                >
                  <span className="text-2xl sm:text-3xl font-light font-serif text-[#29202B] dark:text-[#F3EEE8] block group-hover:underline transition-colors">
                    {formatStatCount(currentUser.followersCount || 0)}
                  </span>
                  <span className="text-[9px] sm:text-[10px] text-[#777078] dark:text-[#D5A6A0] uppercase tracking-[0.12em] font-medium group-hover:text-[#743C49] transition-colors">
                    Followers
                  </span>
                </button>

                <button
                  type="button"
                  onClick={openFollowingModal}
                  className="text-center sm:text-left group cursor-pointer focus:outline-none min-h-[44px]"
                >
                  <span className="text-2xl sm:text-3xl font-light font-serif text-[#29202B] dark:text-[#F3EEE8] block group-hover:underline transition-colors">
                    {formatStatCount(currentUser.followingCount || 0)}
                  </span>
                  <span className="text-[9px] sm:text-[10px] text-[#777078] dark:text-[#D5A6A0] uppercase tracking-[0.12em] font-medium group-hover:text-[#743C49] transition-colors">
                    Following
                  </span>
                </button>

                <div className="text-center sm:text-left">
                  <span className="text-2xl sm:text-3xl font-light font-serif text-[#29202B] dark:text-[#F3EEE8] inline-flex items-center justify-center sm:justify-start gap-1">
                    {wardrobe.length}
                    <Lock className="w-3 h-3 text-[#777078] opacity-70" />
                  </span>
                  <span className="block text-[9px] sm:text-[10px] text-[#777078] dark:text-[#D5A6A0] uppercase tracking-[0.12em] font-medium">Wardrobe</span>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Style Preferences & Wardrobe Analytics Box */}
        <div className="grid grid-cols-1 md:grid-cols-12 gap-6 mb-8">
          {/* Style Preferences */}
          <div className="md:col-span-7 bg-white dark:bg-[#1F1922] rounded-[3px] p-5 sm:p-6 border border-[#DCD4CC] dark:border-[#392F3E] shadow-xs">
            <div className="flex items-center gap-2 mb-3">
              <Sliders className="w-4 h-4 text-[#743C49] dark:text-[#D5A6A0]" />
              <h3 className="text-[10px] font-mono font-medium uppercase tracking-[0.16em] text-[#777078] dark:text-[#D5A6A0]">
                Style Preferences
              </h3>
            </div>
            <div className="flex flex-wrap gap-2 mb-4">
              {currentUser.preferences.styles.map((style) => (
                <span
                  key={style}
                  className="bg-[#FAF6F0] dark:bg-[#201824] text-[#29202B] dark:text-[#F3EEE8] text-[10px] uppercase tracking-[0.1em] font-medium px-3 py-1.5 rounded-[2px] border border-[#DCD4CC] dark:border-[#392F3E]"
                >
                  {style}
                </span>
              ))}
            </div>

            {currentUser.preferences.favoriteColors && currentUser.preferences.favoriteColors.length > 0 && (
              <p className="text-xs text-[#777078] dark:text-[#DCD4CC] leading-relaxed font-sans">
                <strong className="text-[#29202B] dark:text-[#F3EEE8] font-semibold">Colors:</strong>{' '}
                {currentUser.preferences.favoriteColors.join(', ')}
              </p>
            )}
            <p className="text-xs text-[#777078] dark:text-[#DCD4CC] leading-relaxed mt-1 font-sans">
              <strong className="text-[#29202B] dark:text-[#F3EEE8] font-semibold">Climate:</strong>{' '}
              {currentUser.preferences.climatePreference || 'Moderate'}
            </p>
          </div>

          {/* Lightweight Custom SVG Wardrobe Breakdown */}
          <div className="md:col-span-5 bg-white dark:bg-[#1F1922] rounded-[3px] p-5 sm:p-6 border border-[#DCD4CC] dark:border-[#392F3E] shadow-xs flex flex-col justify-between">
            <div className="flex items-center justify-between mb-3">
              <span className="text-[10px] font-mono font-medium uppercase tracking-[0.16em] text-[#777078] dark:text-[#D5A6A0] flex items-center gap-1.5">
                <PieIcon className="w-3.5 h-3.5 text-[#743C49] dark:text-[#D5A6A0]" />
                Wardrobe Mix
              </span>
              <span className="text-xs font-mono text-[#777078] dark:text-[#DCD4CC]">{wardrobe.length} Pieces</span>
            </div>

            {categoryData.length === 0 ? (
              <div className="h-32 flex items-center justify-center text-xs text-[#6D7068] dark:text-[#A89E9B]">
                No categorized items yet
              </div>
            ) : (
              <div className="flex items-center gap-4">
                <div className="relative w-28 h-28 shrink-0">
                  <svg viewBox="0 0 100 100" className="w-full h-full -rotate-90" aria-label="Wardrobe mix chart">
                    {(() => {
                      const total = categoryData.reduce((sum, d) => sum + d.value, 0) || 1;
                      const radius = 38;
                      const circumference = 2 * Math.PI * radius;
                      let cumulative = 0;

                      return categoryData.map((entry, idx) => {
                        const fraction = entry.value / total;
                        const gap = categoryData.length > 1 ? 2.5 : 0;
                        const segLength = Math.max(2, fraction * circumference - gap);
                        const offset = -cumulative * circumference;
                        cumulative += fraction;
                        const isHovered = hoveredCatIndex === idx;

                        return (
                          <circle
                            key={entry.name}
                            cx="50"
                            cy="50"
                            r={radius}
                            fill="none"
                            stroke={entry.color}
                            strokeWidth={isHovered ? 13 : 10}
                            strokeDasharray={`${segLength} ${circumference}`}
                            strokeDashoffset={offset}
                            className="transition-all duration-150 cursor-pointer"
                            onMouseEnter={() => setHoveredCatIndex(idx)}
                            onMouseLeave={() => setHoveredCatIndex(null)}
                          />
                        );
                      });
                    })()}
                  </svg>
                  <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none text-center">
                    <span className="text-base font-sans font-extrabold text-[#29202B] dark:text-[#F3EEE8] leading-none">
                      {hoveredCatIndex !== null && categoryData[hoveredCatIndex]
                        ? categoryData[hoveredCatIndex].value
                        : wardrobe.length}
                    </span>
                    <span className="text-[9px] font-mono uppercase tracking-wider text-[#6D7068] dark:text-[#A89E9B] mt-0.5 max-w-[60px] truncate">
                      {hoveredCatIndex !== null && categoryData[hoveredCatIndex]
                        ? categoryData[hoveredCatIndex].name
                        : 'Total'}
                    </span>
                  </div>
                </div>

                <div className="flex-1 min-w-0 space-y-1.5">
                  {categoryData.map((entry, idx) => (
                    <div
                      key={entry.name}
                      onMouseEnter={() => setHoveredCatIndex(idx)}
                      onMouseLeave={() => setHoveredCatIndex(null)}
                      className="flex items-center justify-between text-xs cursor-default"
                    >
                      <span className="flex items-center gap-1.5 min-w-0">
                        <span
                          className="w-2.5 h-2.5 rounded-[2px] shrink-0"
                          style={{ backgroundColor: entry.color }}
                        />
                        <span className="truncate text-[#29202B] dark:text-[#F3EEE8] font-medium">
                          {entry.name}
                        </span>
                      </span>
                      <span className="font-mono text-[11px] text-[#6D7068] dark:text-[#A89E9B] ml-2">
                        {entry.value}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Profile Tabs Navigation */}
        <div className="flex items-center gap-6 border-b border-[#DCD4CC] dark:border-[#392F3E] mb-6 overflow-x-auto hide-scrollbar">
          {[
            { id: 'Styling', label: 'Styling Profile & Routine', count: undefined, icon: Sliders },
            { id: 'Posts', label: 'Lookbook Posts', count: myPosts.length, icon: Grid },
            { id: 'Moments', label: '24h Moments', count: myMoments.length, icon: Clock },
            { id: 'Saved', label: 'Saved Looks', count: savedPosts.length, icon: Bookmark },
            { id: 'Collections', label: 'Curated Moodboards', count: collections.length, icon: FolderHeart },
          ].map((tab) => {
            const Icon = tab.icon;
            const isCurrent = activeTab === tab.id;

            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id as any)}
                className={`pb-3 min-h-[44px] text-xs font-medium uppercase tracking-[0.12em] transition-all whitespace-nowrap flex items-center gap-2 relative ${
                  isCurrent
                    ? 'text-[#743C49] dark:text-[#D5A6A0] font-semibold'
                    : 'text-[#777078] hover:text-[#29202B] dark:hover:text-[#F3EEE8]'
                }`}
              >
                <Icon className={`w-3.5 h-3.5 ${isCurrent ? 'text-[#743C49] dark:text-[#D5A6A0]' : 'text-[#777078]'}`} />
                <span>{tab.label}</span>
                {typeof tab.count === 'number' && (
                  <span className="text-[10px] font-mono text-[#777078] ml-0.5">({tab.count})</span>
                )}
                {isCurrent && (
                  <div className="absolute bottom-0 inset-x-0 h-0.5 bg-[#743C49] dark:bg-[#D5A6A0]" />
                )}
              </button>
            );
          })}
        </div>

        {/* Tab 0: Dedicated Styling Profile & Weekly Routine */}
        {activeTab === 'Styling' && (
          <div className="mb-12">
            <StylingProfileManager />
          </div>
        )}

        {/* Tab 1: Lookbook Posts */}
        {activeTab === 'Posts' && (
          <div>
            <div className="flex items-center justify-between mb-6">
              <div>
                <h2 className="text-xl font-normal font-serif text-[#29202B] dark:text-[#F3EEE8]">
                  Your Lookbook
                </h2>
                <p className="text-xs text-[#777078] dark:text-[#DCD4CC]">
                  Published outfit stories and lookbook entries
                </p>
              </div>
              <Button
                variant="primary"
                size="sm"
                onClick={() => navigate('/create?type=post')}
                icon={<Plus className="w-3.5 h-3.5" />}
                className="rounded-[2px] bg-[#743C49] hover:bg-[#5b2f3a] text-white uppercase tracking-[0.14em] text-xs font-semibold"
              >
                Create Post
              </Button>
            </div>

            {isLoadingPosts ? (
              <div className="py-16 bg-white dark:bg-[#1F1922] rounded-[3px] border border-[#DCD4CC] dark:border-[#392F3E] flex flex-col items-center gap-3">
                <AtelierSpinner size="md" />
                <p className="text-xs text-[#6D7068] dark:text-[#A89E9B]">Loading posts...</p>
              </div>
            ) : myPosts.length === 0 ? (
              <div className="text-center py-20 bg-white dark:bg-[#1F1922] rounded-[3px] border border-[#DCD4CC] dark:border-[#392F3E] p-8 shadow-xs">
                <Grid className="w-8 h-8 text-[#777078] mx-auto mb-2 opacity-60" />
                <h3 className="font-serif text-xl font-normal text-[#29202B] dark:text-[#F3EEE8] mb-1">
                  No Lookbook Posts Yet
                </h3>
                <p className="text-xs text-[#777078] dark:text-[#DCD4CC] max-w-sm mx-auto mb-4 font-sans">
                  Publish permanent fashion posts with tagged garments to curate your personal style journal.
                </p>
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => navigate('/create?type=post')}
                  className="rounded-[2px] bg-[#743C49] hover:bg-[#5b2f3a] text-white uppercase tracking-[0.14em] text-xs font-semibold"
                >
                  Create First Post
                </Button>
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
                {myPosts.map((post) => (
                  <PostCard key={post.id} post={post} onDelete={handleDeletePost} />
                ))}
              </div>
            )}
          </div>
        )}

        {/* Tab 2: 24h Moments */}
        {activeTab === 'Moments' && (
          <div>
            <div className="flex items-center justify-between mb-6">
              <div>
                <h2 className="text-xl font-normal font-serif text-[#29202B] dark:text-[#F3EEE8]">
                  Active 24-Hour Moments
                </h2>
                <p className="text-xs text-[#777078] dark:text-[#DCD4CC]">
                  Ephemeral outfit captures visible to your followers
                </p>
              </div>
              <Button
                variant="primary"
                size="sm"
                onClick={() => setIsAddMomentOpen(true)}
                icon={<Plus className="w-3.5 h-3.5" />}
                className="rounded-[2px] bg-[#743C49] hover:bg-[#5b2f3a] text-white uppercase tracking-[0.14em] text-xs font-semibold"
              >
                Share a Moment
              </Button>
            </div>

            {isLoadingMoments ? (
              <div className="py-16 bg-white dark:bg-[#1F1922] rounded-[3px] border border-[#DCD4CC] dark:border-[#392F3E] flex flex-col items-center gap-3">
                <AtelierSpinner size="md" />
                <p className="text-xs text-[#6D7068] dark:text-[#A89E9B]">Loading moments...</p>
              </div>
            ) : myMoments.length === 0 ? (
              <div className="text-center py-20 bg-white dark:bg-[#1F1922] rounded-[3px] border border-[#DCD4CC] dark:border-[#392F3E] p-8 shadow-xs">
                <Clock className="w-8 h-8 text-[#777078] mx-auto mb-2 opacity-60" />
                <h3 className="font-serif text-xl font-normal text-[#29202B] dark:text-[#F3EEE8] mb-1">
                  No Active 24-Hour Moments
                </h3>
                <p className="text-xs text-[#777078] dark:text-[#DCD4CC] max-w-sm mx-auto mb-4 font-sans">
                  Capture short-lived outfit moments visible to your followers for 24 hours.
                </p>
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => setIsAddMomentOpen(true)}
                  className="rounded-[2px] bg-[#743C49] hover:bg-[#5b2f3a] text-white uppercase tracking-[0.14em] text-xs font-semibold"
                >
                  Capture Moment
                </Button>
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-5">
                {myMoments.map((moment, idx) => (
                  <div
                    key={moment.id}
                    className="relative bg-[#29202B] rounded-[3px] overflow-hidden aspect-[4/5] border border-[#DCD4CC] dark:border-[#392F3E] group shadow-xs cursor-pointer"
                    onClick={() => {
                      setActiveMomentIndex(idx);
                      setViewerOpen(true);
                    }}
                  >
                    <img
                      src={resolveImageUrl(moment.imageUrl) || FALLBACK_POST_IMAGE}
                      alt={moment.caption || 'Outfit moment'}
                      className="w-full h-full object-cover transition-transform duration-500 group-hover:scale-105"
                    />
                    <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-black/20 to-transparent" />
                    
                    <div className="absolute top-3 left-3 px-2 py-0.5 rounded-[2px] bg-black/60 text-white backdrop-blur-md text-[11px] font-semibold flex items-center gap-1 font-mono">
                      <Clock className="w-3 h-3 text-[#D5A6A0]" />
                      <span>{formatTimeRemaining(moment.timeRemainingSeconds)}</span>
                    </div>

                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleDeleteMoment(moment.id);
                      }}
                      className="absolute top-3 right-3 p-1.5 rounded-[2px] bg-black/60 text-white hover:bg-[#743C49] transition-colors"
                      title="Delete moment"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>

                    <div className="absolute bottom-3 inset-x-3 text-white">
                      {moment.caption && (
                        <p className="text-xs line-clamp-1 mb-1 font-sans">{moment.caption}</p>
                      )}
                      <div className="flex items-center gap-2 text-xs text-white/80 font-mono">
                        <span className="flex items-center gap-1">
                          <Heart className="w-3 h-3 text-[#D5A6A0] fill-[#D5A6A0]" />
                          {moment.likesCount}
                        </span>
                        {moment.occasion && (
                          <span className="text-[10px] uppercase tracking-wider text-white/60">
                            · {moment.occasion}
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Tab 3: Saved Looks */}
        {activeTab === 'Saved' && (
          <div>
            <div className="flex items-center justify-between mb-6">
              <div>
                <h2 className="text-xl font-bold font-sans text-[#29202B] dark:text-[#F3EEE8]">
                  Saved Looks
                </h2>
                <p className="text-xs text-[#6D7068] dark:text-[#A89E9B]">
                  Posts bookmarked for later
                </p>
              </div>
            </div>

            {savedPosts.length === 0 ? (
              <div className="text-center py-20 bg-white dark:bg-[#1F1922] rounded-[3px] border border-[#DCD4CC] dark:border-[#392F3E] p-8 shadow-xs">
                <Bookmark className="w-8 h-8 text-[#777078] mx-auto mb-2 opacity-60" />
                <h3 className="font-sans font-bold text-lg text-[#29202B] dark:text-[#F3EEE8] mb-1">
                  No saved looks yet
                </h3>
                <p className="text-xs text-[#6D7068] dark:text-[#A89E9B] max-w-sm mx-auto mb-4 font-sans">
                  Bookmark outfits across the feed to save them here.
                </p>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => navigate('/discover')}
                  className="rounded-[2px] border-[#DCD4CC] dark:border-[#392F3E] uppercase tracking-[0.14em] text-xs font-semibold"
                >
                  Find People
                </Button>
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
                {savedPosts.map((post) => (
                  <PostCard key={post.id} post={post} />
                ))}
              </div>
            )}
          </div>
        )}

        {/* Tab 4: Collections */}
        {activeTab === 'Collections' && (
          <div>
            <div className="flex items-center justify-between mb-6">
              <div>
                <h2 className="text-xl font-bold font-sans text-[#29202B] dark:text-[#F3EEE8]">
                  Collections
                </h2>
                <p className="text-xs text-[#6D7068] dark:text-[#A89E9B]">
                  Outfits grouped by season or occasion
                </p>
              </div>
            </div>

            {collections.length === 0 ? (
              <div className="text-center py-20 bg-white dark:bg-[#1F1922] rounded-[3px] border border-[#DCD4CC] dark:border-[#392F3E] p-8 shadow-xs">
                <FolderHeart className="w-8 h-8 text-[#777078] mx-auto mb-2 opacity-60" />
                <h3 className="font-sans font-bold text-lg text-[#29202B] dark:text-[#F3EEE8] mb-1">
                  No collections yet
                </h3>
                <p className="text-xs text-[#6D7068] dark:text-[#A89E9B] max-w-sm mx-auto mb-4 font-sans">
                  Group your saved outfits into collections by season or occasion.
                </p>
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => navigate('/daily-fit?tab=saved')}
                  className="rounded-[2px] bg-[#743C49] hover:bg-[#5b2f3a] text-white uppercase tracking-[0.14em] text-xs font-semibold"
                >
                  Open Saved Looks
                </Button>
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-6">
                {collections.map((col) => (
                  <div
                    key={col.id}
                    className="p-5 bg-white dark:bg-[#1F1922] rounded-[3px] border border-[#DCD4CC] dark:border-[#392F3E] shadow-xs"
                  >
                    <h4 className="font-sans font-bold text-base text-[#29202B] dark:text-[#F3EEE8] mb-1">
                      {col.name}
                    </h4>
                    <p className="text-xs text-[#6D7068] dark:text-[#A89E9B] line-clamp-2 mb-3">
                      {col.description || 'Outfit collection'}
                    </p>
                    <span className="text-[10px] font-mono text-[#743C49] dark:text-[#D5A6A0] uppercase tracking-wider">
                      {col.outfitIds.length} {col.outfitIds.length === 1 ? 'Outfit' : 'Outfits'}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </PullToRefresh>

      {/* Edit Profile Modal */}
      {isEditProfileOpen && (
        <Suspense fallback={null}>
          <EditProfileModal
            isOpen={isEditProfileOpen}
            onClose={() => setIsEditProfileOpen(false)}
          />
        </Suspense>
      )}

      {/* Followers / Following List Modal */}
      {userListModalOpen && (
        <Suspense fallback={null}>
          <UserListModal
            isOpen={userListModalOpen}
            onClose={() => setUserListModalOpen(false)}
            userId={currentUser.id}
            initialTab={userListInitialTab}
            username={currentUser.username}
          />
        </Suspense>
      )}

      {/* Add Moment Modal */}
      {isAddMomentOpen && (
        <Suspense fallback={null}>
          <AddMomentModal
            isOpen={isAddMomentOpen}
            onClose={() => setIsAddMomentOpen(false)}
            onSuccess={(newMoment) => {
              setMyMoments((prev) => [newMoment, ...prev]);
              setIsAddMomentOpen(false);
              showToast('Outfit moment published successfully!', 'success');
            }}
          />
        </Suspense>
      )}

      {/* Moment Viewer Modal */}
      {viewerOpen && (
        <Suspense fallback={null}>
          <MomentViewerModal
            isOpen={viewerOpen}
            moments={myMoments}
            initialIndex={activeMomentIndex}
            onClose={() => setViewerOpen(false)}
          />
        </Suspense>
      )}
    </AppShell>
  );
};
