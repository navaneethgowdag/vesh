import React, { useState, useEffect, useCallback, useMemo, lazy, Suspense } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bell } from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { PullToRefresh } from '../components/ui/PullToRefresh';
import { DailyEditRecommendation } from '../components/recommendation/DailyEditRecommendation';
import { StoriesTray } from '../components/moments/StoriesTray';
import type { StoryGroup } from '../components/moments/StoryViewerModal';
import { FollowingPostsFeed } from '../components/feed/FollowingPostsFeed';
import { useApp, useCurrentUser } from '../context/AppContext';
import { api } from '../services/api';
import { OutfitMoment } from '../types';

const StoryViewerModal = lazy(() =>
  import('../components/moments/StoryViewerModal').then((m) => ({ default: m.StoryViewerModal }))
);
const AddMomentModal = lazy(() =>
  import('../components/feed/AddMomentModal').then((m) => ({ default: m.AddMomentModal }))
);

const SEEN_MOMENTS_STORAGE_KEY = 'tailorbird_seen_moments';

export const Home: React.FC = () => {
  const navigate = useNavigate();
  const currentUser = useCurrentUser();
  const {
    wardrobe,
    weather,
    dailyFit,
    dailyFitError,
    activeOccasion,
    loadActiveDailyFit,
    regenerateDailyFit,
    wearDailyFit,
    undoWearDailyFit,
    isGeneratingDailyFit,
    showToast,
    unreadNotifsCount,
  } = useApp();

  // 24-Hour Moments State
  const [followingMoments, setFollowingMoments] = useState<OutfitMoment[]>([]);
  const [myMoments, setMyMoments] = useState<OutfitMoment[]>([]);
  const [isMomentsLoading, setIsMomentsLoading] = useState<boolean>(true);
  const [viewerOpen, setViewerOpen] = useState<boolean>(false);
  const [activeGroupIndex, setActiveGroupIndex] = useState<number>(0);
  const [isAddMomentOpen, setIsAddMomentOpen] = useState<boolean>(false);

  // Track seen moments in localStorage
  const [seenMomentIds, setSeenMomentIds] = useState<Set<string>>(() => {
    try {
      const raw = localStorage.getItem(SEEN_MOMENTS_STORAGE_KEY);
      if (raw) return new Set(JSON.parse(raw));
    } catch {
      // quiet
    }
    return new Set<string>();
  });

  // Time-aware greeting
  const getGreeting = () => {
    const hour = new Date().getHours();
    if (hour < 12) return 'Good morning';
    if (hour < 18) return 'Good afternoon';
    return 'Good evening';
  };

  const formattedDate = new Intl.DateTimeFormat('en-US', {
    weekday: 'long',
    month: 'long',
    day: 'numeric',
  }).format(new Date());

  const momentsFetchedForUserRef = React.useRef<string | null>(null);
  const dailyFitInitRef = React.useRef<boolean>(false);

  // Fetch 24-Hour Moments independently from dailyFit so recommendation updates NEVER refetch Home feed
  const loadHomeData = useCallback(async () => {
    try {
      setIsMomentsLoading(true);
      const [feedMoments, mine] = await Promise.all([
        api.moments.listFeed(40, 0, true).catch(() => []),
        api.moments.listMine().catch(() => []),
      ]);
      setFollowingMoments(feedMoments);
      setMyMoments(mine);
    } catch (err) {
      console.warn('Home data load error:', err);
    } finally {
      setIsMomentsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!currentUser?.id) return;
    if (momentsFetchedForUserRef.current === currentUser.id) return;
    momentsFetchedForUserRef.current = currentUser.id;
    loadHomeData();
  }, [currentUser?.id, loadHomeData]);

  // Hydrate Daily Fit once when wardrobe is ready and dailyFit isn't loaded yet
  useEffect(() => {
    if (!currentUser?.id || wardrobe.length === 0) return;
    if (dailyFit) {
      dailyFitInitRef.current = true;
      return;
    }
    if (dailyFitInitRef.current) return;
    dailyFitInitRef.current = true;
    loadActiveDailyFit();
  }, [currentUser?.id, wardrobe.length, dailyFit, loadActiveDailyFit]);

  // Handle Regenerate
  const handleRegenerate = async () => {
    if (isGeneratingDailyFit) return;
    await regenerateDailyFit(activeOccasion);
  };

  // Handle Mark Moment Seen
  const handleMarkMomentSeen = useCallback((moment: OutfitMoment) => {
    setSeenMomentIds((prev) => {
      if (prev.has(moment.id)) return prev;
      const updated = new Set(prev).add(moment.id);
      try {
        localStorage.setItem(SEEN_MOMENTS_STORAGE_KEY, JSON.stringify(Array.from(updated)));
      } catch {
        // quiet
      }
      return updated;
    });
  }, []);

  // Handle Like Moment
  const handleLikeMoment = async (moment: OutfitMoment) => {
    try {
      await api.moments.like(moment.id);
      setFollowingMoments((prev) =>
        prev.map((item) =>
          item.id === moment.id
            ? { ...item, isLiked: true, likesCount: item.likesCount + 1 }
            : item
        )
      );
      setMyMoments((prev) =>
        prev.map((item) =>
          item.id === moment.id
            ? { ...item, isLiked: true, likesCount: item.likesCount + 1 }
            : item
        )
      );
    } catch {
      // quiet
    }
  };

  // Handle Moment Created
  const handleMomentCreated = (newMoment: OutfitMoment) => {
    setMyMoments((prev) => [newMoment, ...prev]);
    showToast('24-Hour Moment published successfully!', 'success');
  };

  // Compile all story groups for StoryViewerModal
  const allStoryGroups = useMemo<StoryGroup[]>(() => {
    const groups: StoryGroup[] = [];

    // Group 0: Your Story (if active moments exist)
    if (myMoments.length > 0 && currentUser) {
      groups.push({
        user: {
          id: currentUser.id,
          name: currentUser.name || 'You',
          username: currentUser.username || 'you',
          avatar: currentUser.avatar,
        },
        moments: myMoments,
        hasUnseen: false,
      });
    }

    // Followed accounts grouped by user ID
    const followedMap = new Map<string, StoryGroup>();
    followingMoments.forEach((m) => {
      const uId = m.user.id;
      if (!followedMap.has(uId)) {
        followedMap.set(uId, {
          user: m.user,
          moments: [],
          hasUnseen: false,
        });
      }
      const grp = followedMap.get(uId)!;
      grp.moments.push(m);
      if (!seenMomentIds.has(m.id)) {
        grp.hasUnseen = true;
      }
    });

    groups.push(...Array.from(followedMap.values()));
    return groups;
  }, [myMoments, followingMoments, currentUser, seenMomentIds]);

  const handleOpenStory = (groupIndex: number) => {
    setActiveGroupIndex(groupIndex);
    setViewerOpen(true);
  };

  return (
    <AppShell>
      <PullToRefresh onRefresh={loadHomeData}>
        <div className="max-w-4xl mx-auto space-y-8 sm:space-y-12 select-none">
          {/* Greeting Header */}
          <div className="flex flex-row items-start sm:items-end justify-between gap-3 pb-5 sm:pb-6 border-b border-[#EAE3D8] dark:border-[#36322D]">
            <div className="min-w-0">
              <p className="text-xs font-sans font-semibold text-[#75624D] dark:text-[#C2AB95] mb-1">
                {formattedDate}
              </p>
              <h1 className="text-2xl sm:text-4xl font-sans font-extrabold text-[#25231F] dark:text-[#F8F6F1] tracking-tight leading-tight break-words">
                {getGreeting()},{' '}
                <span className="text-[#743C49] dark:text-[#D5A6A0]">
                  {currentUser?.name?.split(' ')[0] || 'Member'}
                </span>
              </h1>
            </div>

            {/* Notification Bell */}
            <div className="flex items-center gap-2 shrink-0">
              <button
                onClick={() => navigate('/notifications')}
                className="relative p-2.5 rounded-[2px] border border-[#EAE3D8] dark:border-[#36322D] bg-[#FFFFFF] dark:bg-[#211E1B] text-[#75624D] dark:text-[#C2AB95] hover:text-[#25231F] dark:hover:text-[#F8F6F1] transition-colors cursor-pointer"
                title="Notifications"
                aria-label="View notifications"
              >
                <Bell className="w-4 h-4" />
                {unreadNotifsCount > 0 && (
                  <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-rose-600 ring-2 ring-white dark:ring-[#211E1B]" />
                )}
              </button>
            </div>
          </div>

          {/* ----------------------------------------------------------- */}
          {/* SECTION 1: CLOTHING RECOMMENDATIONS (CENTERPIECE) */}
          {/* ----------------------------------------------------------- */}
          <DailyEditRecommendation
            dailyFit={dailyFit}
            dailyFitError={dailyFitError}
            weather={weather}
            activeOccasion={activeOccasion}
            isGenerating={isGeneratingDailyFit}
            wardrobeCount={wardrobe.length}
            onRegenerate={handleRegenerate}
            onRetry={() => loadActiveDailyFit(activeOccasion)}
            onWear={wearDailyFit}
            onUndoWear={undoWearDailyFit}
            showToast={showToast}
          />

          {/* ----------------------------------------------------------- */}
          {/* SECTION 2: 24-HOUR MOMENTS (HORIZONTAL STORIES RAIL) */}
          {/* ----------------------------------------------------------- */}
          <StoriesTray
            currentUser={currentUser}
            myMoments={myMoments}
            followingMoments={followingMoments}
            seenMomentIds={seenMomentIds}
            onOpenStory={handleOpenStory}
            onOpenAddMoment={() => setIsAddMomentOpen(true)}
            isLoading={isMomentsLoading}
          />

          {/* ----------------------------------------------------------- */}
          {/* SECTION 3: POSTS FROM FOLLOWED USERS (FROM YOUR CIRCLE) */}
          {/* ----------------------------------------------------------- */}
          <FollowingPostsFeed />
        </div>

        {/* 24-Hour Moments Story Viewer Modal */}
        {viewerOpen && (
          <Suspense fallback={null}>
            <StoryViewerModal
              isOpen={viewerOpen}
              storyGroups={allStoryGroups}
              initialGroupIndex={activeGroupIndex}
              currentUserId={currentUser?.id}
              onClose={() => setViewerOpen(false)}
              onLike={handleLikeMoment}
              onMarkSeen={handleMarkMomentSeen}
            />
          </Suspense>
        )}

        {/* Add / Upload 24-Hour Moment Modal */}
        {isAddMomentOpen && (
          <Suspense fallback={null}>
            <AddMomentModal
              isOpen={isAddMomentOpen}
              onClose={() => setIsAddMomentOpen(false)}
              onSuccess={handleMomentCreated}
            />
          </Suspense>
        )}
      </PullToRefresh>
    </AppShell>
  );
};
