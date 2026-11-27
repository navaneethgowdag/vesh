import re
from datetime import datetime, timezone, timedelta
from typing import Optional, List, Dict, Any, Set
from uuid import UUID
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_, and_
from fastapi import HTTPException, status
from app.models.post import Post
from app.models.like import Like
from app.models.follow import Follow
from app.models.user import User
from app.models.notification import Notification
from app.models.media_asset import MediaAsset
from app.repositories.social_repository import SocialRepository
from app.services.image_service import image_service
from app.services.media_service import MediaService
from app.services.cache_service import cache_service
from app.core.redis import get_redis_client
from app.models.poll import Poll
from app.services.poll_service import PollService


class MomentService:
    """
    Service managing 24-Hour Ephemeral Outfit Moments for the For You Discovery Experience.
    Decoupled from permanent posts. All moments strictly expire after 24 hours.
    """

    MOMENT_PREFIX = "[MOMENT:24H:"

    def __init__(self, db: Session):
        self.db = db
        self.social_repo = SocialRepository(db)
        self.redis = get_redis_client()

    @classmethod
    def encode_moment_caption(cls, caption: Optional[str], occasion: Optional[str]) -> str:
        occ = (occasion or "Casual Daily").strip()
        body = (caption or "").strip()
        return f"{cls.MOMENT_PREFIX}{occ}]{body}"

    @classmethod
    def decode_moment_caption(cls, raw: str) -> tuple[str, str]:
        """Returns (clean_caption, occasion)."""
        if not raw or not raw.startswith(cls.MOMENT_PREFIX):
            return raw or "", "Casual Daily"
        match = re.match(r"^\[MOMENT:24H:(.*?)\](.*)$", raw)
        if match:
            return match.group(2), match.group(1)
        return raw, "Casual Daily"

    def _get_skipped_ids(self, user_id: Optional[UUID]) -> Set[UUID]:
        if not user_id or not self.redis:
            return set()
        try:
            raw = self.redis.smembers(f"user:{user_id}:skipped_moments")
            return {UUID(r.decode("utf-8") if isinstance(r, bytes) else str(r)) for r in raw}
        except Exception:
            return set()

    def _record_skipped(self, user_id: UUID, moment_id: UUID) -> None:
        if self.redis:
            try:
                key = f"user:{user_id}:skipped_moments"
                self.redis.sadd(key, str(moment_id))
                self.redis.expire(key, 86400)  # 24-hour retention
            except Exception:
                pass

    def _format_moments_batch(
        self,
        moments: List[Post],
        current_user_id: Optional[UUID] = None,
    ) -> List[Dict[str, Any]]:
        """Format multiple moments with batched poll lookup and batched media signing."""
        if not moments:
            return []

        post_ids = [m.id for m in moments]
        poll_service = PollService(self.db)
        polls_map = poll_service.repo.get_polls_by_post_ids(post_ids)
        formatted_polls = poll_service.format_polls_batch(list(polls_map.values()), viewer_id=current_user_id) if polls_map else []
        polls_by_post_id = {str(fp["post_id"]): fp for fp in formatted_polls if fp.get("post_id")}

        media_ids: List[UUID] = []
        for m in moments:
            if getattr(m, "media_asset_id", None):
                media_ids.append(m.media_asset_id)
            if m.user and getattr(m.user, "avatar_media_id", None):
                media_ids.append(m.user.avatar_media_id)
        signed_map = MediaService(self.db).sign_many(list(set(media_ids)), viewer_id=current_user_id) if media_ids else {}

        now = datetime.now(timezone.utc)
        results: List[Dict[str, Any]] = []
        for post in moments:
            clean_caption, occasion = self.decode_moment_caption(post.caption or "")
            created_at = post.created_at
            expires_at = created_at + timedelta(hours=24)
            remaining = max(0, int((expires_at - now).total_seconds()))

            likes_count = len(post.likes) if post.likes else 0
            is_liked = bool(current_user_id and post.likes and any(l.user_id == current_user_id for l in post.likes))
            user = post.user

            moment_signed = signed_map.get(str(post.media_asset_id)) if getattr(post, "media_asset_id", None) else None
            avatar_signed = signed_map.get(str(user.avatar_media_id)) if (user and getattr(user, "avatar_media_id", None)) else None

            results.append({
                "id": post.id,
                "user": {
                    "id": user.id if user else UUID(int=0),
                    "username": user.username if user else "unknown",
                    "name": (user.display_name or user.username) if user else "Unknown",
                    "avatar": user.profile_image_url if user else None,
                    "avatar_media_id": getattr(user, "avatar_media_id", None) if user else None,
                    "avatar_signed_url": avatar_signed["signed_url"] if avatar_signed else None,
                    "is_verified": user.is_verified if user else False,
                    "is_following": False,
                },
                "image_url": post.image_url,
                "media_asset_id": getattr(post, "media_asset_id", None),
                "signed_image_url": moment_signed["signed_url"] if moment_signed else None,
                "signed_url_expires_at": moment_signed["expires_at"] if moment_signed else None,
                "caption": clean_caption,
                "occasion": occasion,
                "tags": [f"#{occasion.replace(' ', '')}"] if occasion else [],
                "created_at": created_at,
                "expires_at": expires_at,
                "time_remaining_seconds": remaining,
                "likes_count": likes_count,
                "is_liked": is_liked,
                "poll": polls_by_post_id.get(str(post.id)),
            })
        return results

    def _format_moment(self, post: Post, current_user_id: Optional[UUID] = None) -> Dict[str, Any]:
        return self._format_moments_batch([post], current_user_id=current_user_id)[0]

    def create_moment(
        self,
        user_id: UUID,
        image_url: str,
        caption: Optional[str] = "",
        occasion: Optional[str] = "Casual Daily",
        tags: Optional[List[str]] = None,
        poll: Optional[Any] = None,
        media_asset_id: Optional[UUID] = None,
    ) -> Dict[str, Any]:
        from app.services.feed_service import _extract_media_id_from_url
        extracted_id = media_asset_id or _extract_media_id_from_url(image_url)
        safe_image_url = f"/api/v1/media/{extracted_id}" if extracted_id else image_service.save_from_base64_if_needed(image_url)
        encoded_caption = self.encode_moment_caption(caption, occasion)

        post = Post(
            user_id=user_id,
            image_url=safe_image_url,
            media_asset_id=extracted_id,
            caption=encoded_caption,
        )
        self.db.add(post)
        self.db.commit()
        self.db.refresh(post)

        if extracted_id:
            asset = self.db.query(MediaAsset).filter(MediaAsset.id == extracted_id, MediaAsset.user_id == user_id).first()
            if asset:
                asset.asset_type = "moment"
                asset.entity_id = post.id
                self.db.commit()
                self.db.refresh(post)

        # Optional attached poll (expires with moment)
        if poll:
            poll_service = PollService(self.db)
            expires_at = post.created_at + timedelta(hours=24)
            if hasattr(poll, "model_copy"):
                poll_payload = poll.model_copy()
                poll_payload.content_type = "moment"
                poll_payload.post_id = post.id
            else:
                from app.schemas.poll import PollCreate
                poll_payload = PollCreate(
                    question=poll.question,
                    options=poll.options,
                    duration_hours=24,
                    expires_at=expires_at,
                    allow_vote_change=getattr(poll, "allow_vote_change", False),
                    show_results_before_vote=getattr(poll, "show_results_before_vote", False),
                    allow_creator_vote=getattr(poll, "allow_creator_vote", False),
                    content_type="moment",
                    post_id=post.id,
                )
            poll_service.create_poll(
                creator_user_id=user_id,
                poll_in=poll_payload,
                default_post_id=post.id,
                default_expires_at=expires_at,
            )

        cache_service.invalidate_moments()
        return self._format_moment(post, user_id)

    def is_viewer_eligible(self, creator_id: UUID, viewer_id: Optional[UUID]) -> bool:
        """
        Following-Only Audience Rule:
        A moment created by creator A is visible to viewer V if and only if:
        V follows A.
        The creator themselves is always eligible to view their own moment.
        Unauthenticated viewers (viewer_id is None) are not eligible.
        """
        if not viewer_id:
            return False
        if creator_id == viewer_id:
            return True
        is_following = (
            self.db.query(Follow.id)
            .filter(Follow.follower_id == viewer_id, Follow.following_id == creator_id)
            .first()
        )
        return is_following is not None

    def get_discovery_feed(
        self,
        current_user_id: Optional[UUID] = None,
        limit: int = 30,
        offset: int = 0,
        include_seen: bool = False,
    ) -> List[Dict[str, Any]]:
        """
        Returns active unexpired 24-hour outfit moments for For You discovery.
        Following-Only Audience Rule:
        Only shows moments from creators where:
        current_user follows creator.
        Excludes current user's own moments.
        If include_seen is False, also excludes already liked and skipped moments.
        Unauthenticated requests receive [].
        """
        if not current_user_id:
            return []

        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)

        following_subq = (
            self.db.query(Follow.following_id)
            .filter(Follow.follower_id == current_user_id)
            .scalar_subquery()
        )

        q = (
            self.db.query(Post)
            .options(joinedload(Post.user), joinedload(Post.likes))
            .filter(
                Post.caption.like(f"{self.MOMENT_PREFIX}%"),
                Post.created_at >= cutoff,
                Post.user_id != current_user_id,
                Post.user_id.in_(following_subq),
            )
        )

        if not include_seen:
            # Exclude already liked moments
            liked_subq = self.db.query(Like.post_id).filter(Like.user_id == current_user_id).scalar_subquery()
            q = q.filter(~Post.id.in_(liked_subq))

            # Exclude skipped moments
            skipped_ids = self._get_skipped_ids(current_user_id)
            if skipped_ids:
                q = q.filter(~Post.id.in_(skipped_ids))

        moments = (
            q.order_by(Post.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        return self._format_moments_batch(moments, current_user_id)

    def get_moment_by_id(self, moment_id: UUID, viewer_id: Optional[UUID]) -> Dict[str, Any]:
        """
        Retrieves a single moment by ID.
        Strictly enforces:
        1. Moment exists and has not expired (within 24h).
        2. Viewer satisfies the mutual-union audience rule (or is creator).
        """
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        post = (
            self.db.query(Post)
            .options(joinedload(Post.user), joinedload(Post.likes))
            .filter(
                Post.id == moment_id,
                Post.caption.like(f"{self.MOMENT_PREFIX}%"),
                Post.created_at >= cutoff,
            )
            .first()
        )
        if not post:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Outfit moment not found or expired",
            )

        if not self.is_viewer_eligible(post.user_id, viewer_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to view this outfit moment",
            )

        return self._format_moment(post, viewer_id)

    def get_user_moments(self, user_id: UUID, limit: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
        """Returns the authenticated creator's active (unexpired) 24-hour moments."""
        return self.get_user_moments_for_viewer(creator_id=user_id, viewer_id=user_id, limit=limit, offset=offset)

    def get_user_moments_for_viewer(
        self,
        creator_id: UUID,
        viewer_id: Optional[UUID],
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """Returns active (unexpired) 24-hour moments for a creator, formatted for the viewer."""
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        moments = (
            self.db.query(Post)
            .options(joinedload(Post.user), joinedload(Post.likes))
            .filter(
                Post.user_id == creator_id,
                Post.caption.like(f"{self.MOMENT_PREFIX}%"),
                Post.created_at >= cutoff,
            )
            .order_by(Post.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        return self._format_moments_batch(moments, viewer_id)

    def like_moment(self, moment_id: UUID, user_id: UUID) -> Dict[str, Any]:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        post = (
            self.db.query(Post)
            .filter(
                Post.id == moment_id,
                Post.caption.like(f"{self.MOMENT_PREFIX}%"),
                Post.created_at >= cutoff,
            )
            .first()
        )
        if not post:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Outfit moment not found or expired",
            )

        if not self.is_viewer_eligible(post.user_id, user_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to interact with this outfit moment",
            )

        # Check existing like (concurrency safe)
        existing_like = self.db.query(Like).filter(Like.post_id == moment_id, Like.user_id == user_id).first()
        if not existing_like:
            like = Like(user_id=user_id, post_id=moment_id)
            self.db.add(like)

            # Notify creator once if not self
            if post.user_id != user_id:
                liker = self.db.query(User).filter(User.id == user_id).first()
                liker_name = liker.display_name if liker else "Someone"
                notif = (
                    self.db.query(Notification)
                    .filter(
                        Notification.user_id == post.user_id,
                        Notification.type == "moment_like",
                        Notification.message.like(f"{liker_name} liked your 24-hour outfit moment%"),
                    )
                    .first()
                )
                if not notif:
                    self.social_repo.create_notification(
                        user_id=post.user_id,
                        type="moment_like",
                        title="New Moment Like",
                        message=f"{liker_name} liked your 24-hour outfit moment in For You",
                    )
            self.db.commit()

        # Mark as seen/liked so it does not repeat
        self._record_skipped(user_id, moment_id)
        return {"moment_id": moment_id, "action": "liked", "success": True}

    def skip_moment(self, moment_id: UUID, user_id: UUID) -> Dict[str, Any]:
        """
        Skip a moment without liking or creating a notification.
        Persists skip to avoid showing the moment again in For You.
        Enforces existence, expiration, and audience eligibility.
        """
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        post = (
            self.db.query(Post)
            .filter(
                Post.id == moment_id,
                Post.caption.like(f"{self.MOMENT_PREFIX}%"),
                Post.created_at >= cutoff,
            )
            .first()
        )
        if not post:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Outfit moment not found or expired",
            )

        if not self.is_viewer_eligible(post.user_id, user_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to interact with this outfit moment",
            )

        self._record_skipped(user_id, moment_id)
        return {"moment_id": moment_id, "action": "skipped", "success": True}

    def delete_moment(self, moment_id: UUID, user_id: UUID) -> None:
        post = self.db.query(Post).filter(Post.id == moment_id).first()
        if not post:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outfit moment not found")
        if post.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to delete this moment",
            )
        if getattr(post, "media_asset_id", None):
            try:
                MediaService(self.db).delete_media_asset(post.media_asset_id, user_id)
            except Exception:
                pass
        self.social_repo.delete_post(post)
        cache_service.invalidate_moments()
