import logging
import os
import threading
import uuid
from typing import Optional, Dict, Any, List
from uuid import UUID
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from rq import Queue, Retry, Worker

from app.core.config import settings
from app.core.redis import get_rq_redis_client, get_redis_client
from app.models.background_job import BackgroundJob
from app.jobs.clothing_jobs import process_clothing_analysis_job, process_garment_image_job
from app.repositories.suggestion_cache_repository import get_known_tables

logger = logging.getLogger(__name__)

DEFAULT_QUEUE_NAME = "stylesphere-default"

# In-memory job cache for robust background job tracking (bounded to prevent memory growth)
_IN_MEMORY_JOBS: Dict[str, BackgroundJob] = {}
_MAX_IN_MEMORY_JOBS = 250
_WORKER_CHECK_CACHE: Dict[str, tuple[float, bool]] = {}
_WORKER_CHECK_TTL_SECONDS = 5.0
# Bound concurrent fallback CPU threads so burst uploads/retries cannot exhaust worker RAM/CPU
_FALLBACK_THREAD_SEMAPHORE = threading.BoundedSemaphore(value=4)


def _cache_in_memory_job(job_id: str, job: BackgroundJob) -> None:
    if len(_IN_MEMORY_JOBS) >= _MAX_IN_MEMORY_JOBS and job_id not in _IN_MEMORY_JOBS:
        try:
            oldest_key = next(iter(_IN_MEMORY_JOBS))
            _IN_MEMORY_JOBS.pop(oldest_key, None)
        except StopIteration:
            pass
    _IN_MEMORY_JOBS[job_id] = job


class JobService:
    def __init__(self, db: Session):
        self.db = db
        self._has_table = self._check_table_exists()

    def _check_table_exists(self) -> bool:
        try:
            return "background_jobs" in get_known_tables(self.db)
        except Exception:
            return False

    @staticmethod
    def _has_active_workers(redis_client, queue_name: str) -> bool:
        """Check whether any live RQ workers are subscribed to queue_name (5s TTL cache)."""
        import time as _time
        now = _time.monotonic()
        cached = _WORKER_CHECK_CACHE.get(queue_name)
        if cached and (now - cached[0]) < _WORKER_CHECK_TTL_SECONDS:
            return cached[1]
        try:
            from rq import Worker
            workers = Worker.all(connection=redis_client)
            active = any(queue_name in [q.name for q in w.queues] for w in workers)
            _WORKER_CHECK_CACHE[queue_name] = (now, active)
            return active
        except Exception as e:
            logger.debug(f"[JobService] Worker heartbeat check notice: {e}")
            return False

    def enqueue_clothing_analysis(
        self,
        user_id: UUID,
        image_url: Optional[str] = None,
        clothing_id: Optional[UUID] = None,
    ) -> BackgroundJob:
        """
        Durable job creation:
        1. Persists JobRecord in PostgreSQL with 'queued' status.
        2. If active RQ workers are listening on Redis, enqueues into Redis queue.
        3. If Redis is offline or no workers are listening, executes via non-blocking background thread.
        """
        job_id = uuid.uuid4()
        payload_ref = {}
        if image_url:
            payload_ref["image_url"] = image_url
        if clothing_id:
            payload_ref["clothing_id"] = str(clothing_id)

        job = BackgroundJob(
            id=job_id,
            user_id=user_id,
            job_type="clothing_analysis",
            status="queued",
            payload_ref=payload_ref,
            retry_count=0,
        )
        _IN_MEMORY_JOBS[str(job_id)] = job
        if self._has_table:
            try:
                self.db.add(job)
                self.db.commit()
                self.db.refresh(job)
            except Exception as dbe:
                logger.warning(f"Could not persist background job record: {dbe}")
                self.db.rollback()

        job_id_str = str(job_id)
        user_id_str = str(user_id)
        clothing_id_str = str(clothing_id) if clothing_id else None

        # 2. Check for active RQ workers on Redis
        redis_client = get_rq_redis_client() if settings.REDIS_ENABLED else None
        if redis_client is not None:
            try:
                if self._has_active_workers(redis_client, DEFAULT_QUEUE_NAME):
                    q = Queue(DEFAULT_QUEUE_NAME, connection=redis_client)
                    q.enqueue(
                        process_clothing_analysis_job,
                        job_id_str,
                        user_id_str,
                        image_url,
                        clothing_id=clothing_id_str,
                        job_id=job_id_str,
                        retry=Retry(max=3, interval=[5, 25, 120]),
                        job_timeout=180,
                    )
                    logger.info(f"[JobService:Enqueued] job_id={job_id_str}, type=clothing_analysis into RQ queue='{DEFAULT_QUEUE_NAME}'")
                    return job
                else:
                    logger.info(f"[JobService] No active RQ workers listening on '{DEFAULT_QUEUE_NAME}'. Routing to background thread fallback.")
            except Exception as e:
                logger.warning(f"[JobService] Failed to enqueue job {job_id_str} into Redis ({e}). Routing to fallback.")

        # 3. Fallback execution via background thread (to keep API non-blocking)
        def _run_analysis_worker():
            try:
                logger.info(f"[JobService] Executing analysis job {job_id_str} via background daemon thread.")
                process_clothing_analysis_job(
                    job_id=job_id_str,
                    user_id=user_id_str,
                    image_url=image_url,
                    clothing_id=clothing_id_str,
                )
            except Exception as exc:
                logger.error(f"[JobService] Background thread execution error for {job_id_str}: {exc}")

        worker_thread = threading.Thread(
            target=_run_analysis_worker,
            name=f"analysis-proc-{job_id_str[:8]}",
            daemon=True,
        )
        worker_thread.start()
        logger.info(f"[JobService:StartedFallbackThread] job_id={job_id_str}")
        return job

    def enqueue_garment_processing(
        self,
        user_id: UUID,
        clothing_id: UUID,
        batch_id: Optional[UUID] = None,
        sequence_order: int = 0,
    ) -> BackgroundJob:
        """
        Durable job creation for garment segmentation and catalog generation:
        1. Persists JobRecord in PostgreSQL with 'queued' status.
        2. Enqueues job into Redis with bounded retries & backoff if workers are active.
        3. If Redis is disabled/offline or no workers are active, runs in background thread
           to return immediate HTTP response without blocking and prevent stuck jobs.
        """
        job_id = uuid.uuid4()
        payload_ref = {"clothing_id": str(clothing_id)}
        if batch_id:
            payload_ref["batch_id"] = str(batch_id)
            payload_ref["sequence_order"] = sequence_order
        job = BackgroundJob(
            id=job_id,
            user_id=user_id,
            job_type="garment_processing",
            status="queued",
            payload_ref=payload_ref,
            retry_count=0,
        )
        _IN_MEMORY_JOBS[str(job_id)] = job
        if self._has_table:
            try:
                self.db.add(job)
                self.db.commit()
                self.db.refresh(job)
            except Exception as dbe:
                logger.warning(f"Could not persist background job record: {dbe}")
                self.db.rollback()

        job_id_str = str(job_id)
        user_id_str = str(user_id)
        clothing_id_str = str(clothing_id)

        # 1. Enqueue to RQ if Redis is enabled AND active workers are listening
        redis_client = get_rq_redis_client() if settings.REDIS_ENABLED else None
        if redis_client is not None:
            try:
                has_workers = self._has_active_workers(redis_client, DEFAULT_QUEUE_NAME)
                if has_workers:
                    q = Queue(DEFAULT_QUEUE_NAME, connection=redis_client)
                    q.enqueue(
                        process_garment_image_job,
                        job_id_str,
                        user_id_str,
                        clothing_id_str,
                        job_id=job_id_str,
                        retry=Retry(max=2, interval=[5, 20]),
                        job_timeout=180,
                    )
                    logger.info(f"[JobService:Enqueued] job_id={job_id_str}, clothing_id={clothing_id_str} into RQ queue '{DEFAULT_QUEUE_NAME}' (Worker Active)")
                    return job
                else:
                    logger.info(f"[JobService] No active RQ workers listening on '{DEFAULT_QUEUE_NAME}'. Dispatching background thread execution.")
            except Exception as e:
                logger.warning(f"[JobService] Failed to enqueue job {job_id_str} into Redis ({e}). Routing to fallback.")

        # 2. Resilient background execution fallback (bounded concurrency so bursts don't exhaust CPU/RAM)
        def _run_worker():
            with _FALLBACK_THREAD_SEMAPHORE:
                try:
                    logger.info(f"[JobService] Executing garment job {job_id_str} via background daemon thread (clothing_id={clothing_id_str}).")
                    process_garment_image_job(
                        job_id=job_id_str,
                        user_id=user_id_str,
                        clothing_id=clothing_id_str,
                    )
                except Exception as exc:
                    logger.error(f"[JobService] Background thread execution error for {job_id_str}: {exc}")

        worker_thread = threading.Thread(
            target=_run_worker,
            name=f"garment-proc-{job_id_str[:8]}",
            daemon=True,
        )
        worker_thread.start()
        logger.info(f"[JobService:StartedFallbackThread] job_id={job_id_str}, clothing_id={clothing_id_str}")
        return job

    def enqueue_garment_processing_batch(
        self,
        batch_items: List[Dict[str, Any]],
    ) -> List[BackgroundJob]:
        """
        Batch-optimized job enqueueing:
        - When active RQ workers are listening, enqueues all items into the Redis queue in FIFO order.
        - When no active RQ workers are listening (e.g. dev, worker offline), dispatches a dedicated
          sequential background batch runner thread that processes items one-by-one in FIFO sequence.
        - Sequential execution prevents database connection pool exhaustion and avoids PyTorch CPU thrashing.
        """
        if not batch_items:
            return []

        jobs: List[BackgroundJob] = []
        redis_client = get_rq_redis_client() if settings.REDIS_ENABLED else None
        q = None
        has_workers = False

        if redis_client is not None:
            try:
                has_workers = self._has_active_workers(redis_client, DEFAULT_QUEUE_NAME)
                if has_workers:
                    q = Queue(DEFAULT_QUEUE_NAME, connection=redis_client)
                else:
                    logger.info(f"[JobService] No active RQ workers on '{DEFAULT_QUEUE_NAME}'. Batch items will run via sequential background worker.")
            except Exception as e:
                logger.warning(f"[JobService] Batch Redis initialization error: {e}")
                q = None
                has_workers = False

        items_for_worker: List[Dict[str, Any]] = []

        for item in batch_items:
            user_id = item["user_id"]
            clothing_id = item["clothing_id"]
            batch_id = item.get("batch_id")
            sequence_order = item.get("sequence_order", 0)

            job_id = uuid.uuid4()
            payload_ref = {"clothing_id": str(clothing_id)}
            if batch_id:
                payload_ref["batch_id"] = str(batch_id)
                payload_ref["sequence_order"] = sequence_order

            job = BackgroundJob(
                id=job_id,
                user_id=user_id,
                job_type="garment_processing",
                status="queued",
                payload_ref=payload_ref,
                retry_count=0,
            )
            _IN_MEMORY_JOBS[str(job_id)] = job
            jobs.append(job)

            job_id_str = str(job_id)
            user_id_str = str(user_id)
            clothing_id_str = str(clothing_id)

            item_dict = {
                "job_id": job_id_str,
                "user_id": user_id_str,
                "clothing_id": clothing_id_str,
                "sequence_order": sequence_order,
            }
            items_for_worker.append(item_dict)

            if q is not None and has_workers:
                try:
                    q.enqueue(
                        process_garment_image_job,
                        job_id_str,
                        user_id_str,
                        clothing_id_str,
                        job_id=job_id_str,
                        retry=Retry(max=2, interval=[5, 20]),
                        job_timeout=180,
                    )
                except Exception as q_err:
                    logger.warning(f"[JobService] Batch Redis enqueue error for item {clothing_id_str}: {q_err}")

        # If no active RQ workers, execute the entire batch sequentially in a dedicated background daemon thread
        if not (q is not None and has_workers):
            # Sort items by sequence_order to ensure strict FIFO execution
            items_for_worker.sort(key=lambda x: x.get("sequence_order", 0))

            def _run_batch_sequentially(items_to_process: List[Dict[str, Any]]):
                logger.info(f"[JobService:BatchWorker] Starting sequential background execution of {len(items_to_process)} items.")
                for b_item in items_to_process:
                    jid = b_item["job_id"]
                    uid = b_item["user_id"]
                    cid = b_item["clothing_id"]
                    try:
                        logger.info(f"[JobService:BatchWorker] Processing clothing_id={cid} (job_id={jid}).")
                        process_garment_image_job(job_id=jid, user_id=uid, clothing_id=cid)
                    except Exception as exc:
                        logger.error(f"[JobService:BatchWorker] Item {cid} processing error: {exc}")
                logger.info(f"[JobService:BatchWorker] Sequential background execution finished for {len(items_to_process)} items.")

            batch_id_str = str(batch_items[0].get("batch_id") or uuid.uuid4())[:8]
            worker_thread = threading.Thread(
                target=_run_batch_sequentially,
                args=(items_for_worker,),
                name=f"batch-seq-{batch_id_str}",
                daemon=True,
            )
            worker_thread.start()
            logger.info(f"[JobService] Started sequential background thread for batch of {len(items_for_worker)} items.")

        if self._has_table and jobs:
            try:
                for j in jobs:
                    self.db.add(j)
                self.db.commit()
            except Exception as dbe:
                logger.warning(f"Could not persist batch background job records: {dbe}")
                self.db.rollback()

        logger.info(f"[JobService] Enqueued batch of {len(jobs)} garment jobs (Redis={q is not None}, WorkersActive={has_workers}).")
        return jobs

    def enqueue_training_job(
        self,
        user_id: UUID,
        training_config: Optional[Dict[str, Any]] = None,
    ) -> BackgroundJob:
        """
        Durable training job creation:
        1. Persists BackgroundJob with job_type='model_training' and status='queued'.
        2. Enqueues job to Redis queue if workers active.
        3. If Redis/RQ is offline or unavailable, runs in dedicated background thread.
        """
        from app.jobs.training_jobs import execute_personal_training_job

        job_id = uuid.uuid4()
        config = training_config or {}

        job = BackgroundJob(
            id=job_id,
            user_id=user_id,
            job_type="model_training",
            status="queued",
            payload_ref={"config": config, "logs": []},
            retry_count=0,
        )
        _IN_MEMORY_JOBS[str(job_id)] = job
        if self._has_table:
            try:
                self.db.add(job)
                self.db.commit()
                self.db.refresh(job)
            except Exception as e:
                logger.warning(f"Could not persist model_training job to DB: {e}")
                self.db.rollback()

        job_id_str = str(job_id)
        user_id_str = str(user_id)

        # Attempt Redis RQ enqueue only if Redis is enabled AND workers are active
        enqueued_to_redis = False
        try:
            r = get_rq_redis_client() if settings.REDIS_ENABLED else None
            if r is not None and self._has_active_workers(r, DEFAULT_QUEUE_NAME):
                q = Queue(DEFAULT_QUEUE_NAME, connection=r)
                q.enqueue(
                    execute_personal_training_job,
                    job_id=job_id_str,
                    user_id=user_id_str,
                    training_config=config,
                    job_timeout=1800,  # 30 minute timeout
                )
                enqueued_to_redis = True
                logger.info(f"[JobService:TrainingEnqueued] job_id={job_id_str} to Redis queue '{DEFAULT_QUEUE_NAME}'")
        except Exception as redis_exc:
            logger.warning(f"[JobService] Redis enqueue unavailable for training ({redis_exc}). Falling back to thread.")

        if not enqueued_to_redis:
            # Fallback daemon background thread
            def _run_training_worker():
                try:
                    execute_personal_training_job(
                        job_id=job_id_str,
                        user_id=user_id_str,
                        training_config=config,
                    )
                except Exception as exc:
                    logger.error(f"[JobService] Training thread error for {job_id_str}: {exc}")

            t = threading.Thread(
                target=_run_training_worker,
                name=f"train-job-{job_id_str[:8]}",
                daemon=True,
            )
            t.start()
            logger.info(f"[JobService:StartedTrainingThread] job_id={job_id_str}")

        return job

    def get_job_status(self, job_id: UUID, user_id: UUID) -> Optional[BackgroundJob]:
        """Fetch job record from PostgreSQL with strict user ownership authorization."""
        if not self._has_table:
            job = _IN_MEMORY_JOBS.get(str(job_id))
            if not job:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
            if job.user_id != user_id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this job")
            return job
        try:
            job = self.db.query(BackgroundJob).filter(BackgroundJob.id == job_id).first()
            if not job:
                job = _IN_MEMORY_JOBS.get(str(job_id))
            if not job:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
            if job.user_id != user_id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this job")
            return job
        except HTTPException:
            raise
        except Exception as e:
            logger.warning(f"Database error querying BackgroundJob: {e}")
            job = _IN_MEMORY_JOBS.get(str(job_id))
            if job and job.user_id == user_id:
                return job
            return None

    def list_jobs_for_user(self, user_id: UUID, limit: int = 20) -> List[BackgroundJob]:
        """List user's recent background jobs."""
        if not self._has_table:
            return [j for j in _IN_MEMORY_JOBS.values() if j.user_id == user_id][:limit]
        try:
            db_jobs = (
                self.db.query(BackgroundJob)
                .filter(BackgroundJob.user_id == user_id)
                .order_by(BackgroundJob.created_at.desc())
                .limit(limit)
                .all()
            )
            if db_jobs:
                return db_jobs
            return [j for j in _IN_MEMORY_JOBS.values() if j.user_id == user_id][:limit]
        except Exception as e:
            logger.warning(f"Database error querying BackgroundJob list: {e}")
            return [j for j in _IN_MEMORY_JOBS.values() if j.user_id == user_id][:limit]

    def list_jobs(
        self,
        user_id: Optional[UUID] = None,
        job_type: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 50,
    ) -> List[BackgroundJob]:
        """List background jobs with optional filtering by user, job_type, and status."""
        jobs: List[BackgroundJob] = []
        if self._has_table:
            try:
                q = self.db.query(BackgroundJob)
                if user_id:
                    q = q.filter(BackgroundJob.user_id == user_id)
                if job_type:
                    q = q.filter(BackgroundJob.job_type == job_type)
                if status:
                    q = q.filter(BackgroundJob.status == status)
                jobs = q.order_by(BackgroundJob.created_at.desc()).limit(limit).all()
            except Exception as e:
                logger.warning(f"Database error querying BackgroundJob list_jobs: {e}")

        mem_jobs = list(_IN_MEMORY_JOBS.values())
        if user_id:
            mem_jobs = [j for j in mem_jobs if j.user_id == user_id]
        if job_type:
            mem_jobs = [j for j in mem_jobs if j.job_type == job_type]
        if status:
            mem_jobs = [j for j in mem_jobs if j.status == status]

        existing_ids = {str(j.id) for j in jobs}
        for mj in mem_jobs:
            if str(mj.id) not in existing_ids:
                jobs.append(mj)

        return sorted(jobs, key=lambda x: str(getattr(x, "created_at", "")) or "", reverse=True)[:limit]

    def get_job(self, job_id: Any) -> Optional[BackgroundJob]:
        """Fetch job record by ID (UUID or str) without user restriction (for admin inspection)."""
        job = None
        jid_str = str(job_id)
        if self._has_table:
            try:
                job = self.db.query(BackgroundJob).filter(BackgroundJob.id == jid_str).first()
            except Exception:
                try:
                    import uuid
                    uid = uuid.UUID(jid_str) if isinstance(jid_str, str) else job_id
                    job = self.db.query(BackgroundJob).filter(BackgroundJob.id == uid).first()
                except Exception as e:
                    logger.warning(f"Database error querying BackgroundJob by ID: {e}")
        if not job:
            job = _IN_MEMORY_JOBS.get(jid_str)
        return job

    def get_job_by_id(self, job_id: Any) -> Optional[BackgroundJob]:
        return self.get_job(job_id)

    # -------------------------------------------------------------------------
    # Asynchronous Recommendation & Weekly Planner RQ Jobs
    # -------------------------------------------------------------------------
    def enqueue_recommendation_job(
        self,
        user_id: UUID,
        request_params: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Enqueue a daily cloth recommendation task onto Redis RQ (or daemon thread fallback)."""
        from app.jobs.recommendation_jobs import (
            get_async_job_state,
            process_daily_recommendation_job,
            set_async_job_state,
        )

        # Deduplicate equivalent pending/queued recommendation jobs across full parameter signature
        import hashlib, json as _json
        req_params = dict(request_params or {})
        canonical_sig_payload = _json.dumps(req_params, sort_keys=True, default=str)
        sig_hash = hashlib.sha256(canonical_sig_payload.encode("utf-8")).hexdigest()[:24]
        dedup_sig = f"{user_id}:{sig_hash}"
        dedup_cache_key = f"_rec_dedup:{dedup_sig}"
        existing_job_id = _WORKER_CHECK_CACHE.get(dedup_cache_key)
        if existing_job_id and isinstance(existing_job_id, tuple):
            ts, prev_jid = existing_job_id
            import time as _time
            if (_time.monotonic() - ts) < 30.0 and isinstance(prev_jid, str):
                prev_state = get_async_job_state(prev_jid)
                if prev_state and prev_state.get("status") in ("queued", "processing"):
                    return prev_state

        if self._has_table:
            try:
                from datetime import datetime, timezone, timedelta
                cutoff = datetime.now(timezone.utc) - timedelta(seconds=120)
                active_rec_jobs = (
                    self.db.query(BackgroundJob)
                    .filter(
                        BackgroundJob.user_id == user_id,
                        BackgroundJob.job_type == "daily_recommendation",
                        BackgroundJob.status.in_(["queued", "processing"]),
                    )
                    .order_by(BackgroundJob.created_at.desc())
                    .limit(5)
                    .all()
                )
                for aj in active_rec_jobs:
                    updated_ts = aj.updated_at or aj.created_at
                    if updated_ts and updated_ts.tzinfo is None:
                        updated_ts = updated_ts.replace(tzinfo=timezone.utc)
                    if updated_ts and updated_ts < cutoff:
                        continue
                    if _json.dumps(aj.payload_ref or {}, sort_keys=True, default=str) == canonical_sig_payload:
                        reused = get_async_job_state(str(aj.id)) or {
                            "job_id": str(aj.id),
                            "user_id": str(aj.user_id),
                            "job_type": aj.job_type,
                            "status": aj.status,
                            "queue_backend": "database",
                            "result": aj.result,
                            "error_message": aj.error_message,
                        }
                        import time as _time
                        _WORKER_CHECK_CACHE[dedup_cache_key] = (_time.monotonic(), str(aj.id))
                        return reused
            except Exception:
                try:
                    self.db.rollback()
                except Exception:
                    pass

        job_id = str(uuid.uuid4())
        user_id_str = str(user_id)
        queue_backend = "background_thread"

        if self._has_table:
            try:
                db_job = BackgroundJob(
                    id=UUID(job_id),
                    user_id=user_id,
                    job_type="daily_recommendation",
                    status="queued",
                    payload_ref=dict(request_params or {}),
                    retry_count=0,
                )
                self.db.add(db_job)
                self.db.commit()
            except Exception as exc:
                logger.debug(f"[JobService] DB recommendation job record notice: {exc}")
                self.db.rollback()

        redis_client = get_rq_redis_client() if settings.REDIS_ENABLED else None
        enqueued_rq = False
        if redis_client is not None:
            try:
                if self._has_active_workers(redis_client, DEFAULT_QUEUE_NAME):
                    q = Queue(DEFAULT_QUEUE_NAME, connection=redis_client)
                    q.enqueue(
                        process_daily_recommendation_job,
                        job_id,
                        user_id_str,
                        dict(request_params or {}),
                        job_id=job_id,
                        retry=Retry(max=2, interval=[3, 10]),
                        job_timeout=180,
                    )
                    enqueued_rq = True
                    queue_backend = "redis_rq"
                    logger.info(f"[JobService:EnqueuedRec] job_id={job_id} on Redis RQ queue='{DEFAULT_QUEUE_NAME}'")
            except Exception as rq_err:
                logger.warning(f"[JobService] Redis RQ enqueue failed for rec {job_id}: {rq_err}")

        initial_state = {
            "job_id": job_id,
            "user_id": user_id_str,
            "job_type": "daily_recommendation",
            "status": "queued",
            "queue_backend": queue_backend,
            "result": None,
            "error_message": None,
        }
        set_async_job_state(job_id, initial_state)
        import time as _time
        _WORKER_CHECK_CACHE[dedup_cache_key] = (_time.monotonic(), job_id)

        if not enqueued_rq:
            def _run_bg():
                try:
                    process_daily_recommendation_job(
                        job_id=job_id,
                        user_id=user_id_str,
                        request_params=dict(request_params or {}),
                    )
                except Exception as exc:
                    logger.error(f"[JobService] Fallback rec thread failed for {job_id}: {exc}")

            t = threading.Thread(target=_run_bg, name=f"rec-job-{job_id[:8]}", daemon=True)
            t.start()

        return initial_state

    def enqueue_weekly_plan_job(
        self,
        user_id: UUID,
        week_start_date: Optional[str] = None,
        force_regenerate: bool = False,
    ) -> Dict[str, Any]:
        """Enqueue a 7-day weekly cloth plan task onto Redis RQ (or daemon thread fallback)."""
        from app.jobs.recommendation_jobs import (
            get_async_job_state,
            process_weekly_plan_job,
            set_async_job_state,
        )

        dedup_cache_key = f"_weekly_dedup:{user_id}:{week_start_date or 'current'}:{bool(force_regenerate)}"
        existing_job_id = _WORKER_CHECK_CACHE.get(dedup_cache_key)
        if existing_job_id and isinstance(existing_job_id, tuple):
            ts, prev_jid = existing_job_id
            import time as _time
            if (_time.monotonic() - ts) < 90.0 and isinstance(prev_jid, str):
                prev_state = get_async_job_state(prev_jid)
                if prev_state and prev_state.get("status") in ("queued", "processing"):
                    return prev_state

        # Cross-worker/refresh DB deduplication: reuse non-stale active weekly job for same user & week
        if self._has_table:
            try:
                from datetime import datetime, timezone, timedelta
                active_cutoff = datetime.now(timezone.utc) - timedelta(seconds=180)
                active_db_jobs = (
                    self.db.query(BackgroundJob)
                    .filter(
                        BackgroundJob.user_id == user_id,
                        BackgroundJob.job_type == "weekly_plan",
                        BackgroundJob.status.in_(["queued", "processing"]),
                    )
                    .order_by(BackgroundJob.created_at.desc())
                    .limit(5)
                    .all()
                )
                for aj in active_db_jobs:
                    payload = aj.payload_ref or {}
                    updated_ts = aj.updated_at or aj.created_at
                    if updated_ts and updated_ts.tzinfo is None:
                        updated_ts = updated_ts.replace(tzinfo=timezone.utc)
                    if updated_ts and updated_ts < active_cutoff:
                        aj.status = "failed"
                        aj.error_message = "Weekly planner worker timed out before finishing."
                        aj.updated_at = datetime.now(timezone.utc)
                        self.db.commit()
                        continue
                    if (
                        payload.get("week_start_date") == week_start_date
                        and bool(payload.get("force_regenerate", False)) == bool(force_regenerate)
                    ):
                        reused_state = get_async_job_state(str(aj.id)) or {
                            "job_id": str(aj.id),
                            "user_id": str(aj.user_id),
                            "job_type": aj.job_type,
                            "status": aj.status,
                            "queue_backend": "database",
                            "result": aj.result,
                            "error_message": aj.error_message,
                        }
                        import time as _time
                        _WORKER_CHECK_CACHE[dedup_cache_key] = (_time.monotonic(), str(aj.id))
                        return reused_state
            except Exception as dedup_err:
                logger.debug(f"[JobService] Weekly job DB dedup notice: {dedup_err}")
                try:
                    self.db.rollback()
                except Exception:
                    pass

        job_id = str(uuid.uuid4())
        user_id_str = str(user_id)
        queue_backend = "background_thread"

        if self._has_table:
            try:
                db_job = BackgroundJob(
                    id=UUID(job_id),
                    user_id=user_id,
                    job_type="weekly_plan",
                    status="queued",
                    payload_ref={"week_start_date": week_start_date, "force_regenerate": force_regenerate},
                    retry_count=0,
                )
                self.db.add(db_job)
                self.db.commit()
            except Exception:
                self.db.rollback()

        redis_client = get_rq_redis_client() if settings.REDIS_ENABLED else None
        enqueued_rq = False
        if redis_client is not None:
            try:
                if self._has_active_workers(redis_client, DEFAULT_QUEUE_NAME):
                    q = Queue(DEFAULT_QUEUE_NAME, connection=redis_client)
                    q.enqueue(
                        process_weekly_plan_job,
                        job_id,
                        user_id_str,
                        week_start_date,
                        force_regenerate,
                        job_id=job_id,
                        retry=Retry(max=2, interval=[5, 15]),
                        job_timeout=300,
                    )
                    enqueued_rq = True
                    queue_backend = "redis_rq"
                    logger.info(f"[JobService:EnqueuedWeekly] job_id={job_id} on Redis RQ queue='{DEFAULT_QUEUE_NAME}'")
            except Exception as rq_err:
                logger.warning(f"[JobService] Redis RQ enqueue failed for weekly plan {job_id}: {rq_err}")

        initial_state = {
            "job_id": job_id,
            "user_id": user_id_str,
            "job_type": "weekly_plan",
            "status": "queued",
            "queue_backend": queue_backend,
            "result": None,
            "error_message": None,
        }
        set_async_job_state(job_id, initial_state)
        import time as _time
        _WORKER_CHECK_CACHE[dedup_cache_key] = (_time.monotonic(), job_id)

        if not enqueued_rq:
            def _run_bg():
                try:
                    process_weekly_plan_job(
                        job_id=job_id,
                        user_id=user_id_str,
                        week_start_date=week_start_date,
                        force_regenerate=force_regenerate,
                    )
                except Exception as exc:
                    logger.error(f"[JobService] Fallback weekly thread failed for {job_id}: {exc}")

            t = threading.Thread(target=_run_bg, name=f"weekly-job-{job_id[:8]}", daemon=True)
            t.start()

        return initial_state

    def get_async_recommendation_job(self, job_id: str, user_id: UUID) -> Dict[str, Any]:
        """Retrieve status/result of an async recommendation or weekly plan job safely for user."""
        from app.jobs.recommendation_jobs import get_async_job_state

        state = get_async_job_state(job_id)
        if state:
            if str(state.get("user_id")) != str(user_id):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this job")
            return state

        try:
            db_job = self.get_job_status(UUID(job_id), user_id)
            if db_job:
                # Stale crashed-worker recovery: fail jobs stuck >180s without update
                if db_job.status in ("queued", "processing"):
                    from datetime import datetime, timezone, timedelta
                    updated_ts = db_job.updated_at or db_job.created_at
                    if updated_ts and updated_ts.tzinfo is None:
                        updated_ts = updated_ts.replace(tzinfo=timezone.utc)
                    if updated_ts and updated_ts < (datetime.now(timezone.utc) - timedelta(seconds=180)):
                        db_job.status = "failed"
                        db_job.error_message = "Background worker did not complete within 180 seconds. Please retry."
                        db_job.updated_at = datetime.now(timezone.utc)
                        try:
                            self.db.commit()
                        except Exception:
                            self.db.rollback()
                return {
                    "job_id": str(db_job.id),
                    "user_id": str(db_job.user_id),
                    "job_type": db_job.job_type,
                    "status": db_job.status,
                    "queue_backend": "database",
                    "result": db_job.result,
                    "error_message": db_job.error_message,
                }
        except HTTPException:
            raise
        except Exception:
            pass

        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recommendation job not found")
