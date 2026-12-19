import logging
import os
import re
import tempfile

from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Callable
from uuid import uuid4

from app.api.schemas import (
    JobOperation,
    JobRecord,
    JobResult,
)


logger = logging.getLogger(__name__)


ACTIVE_JOB_STATUSES = {
    "queued",
    "running",
}

JOB_ID_PATTERN = re.compile(
    r"job_[a-f0-9]{32}"
)


ProgressCallback = Callable[[str, str], None]

JobRunner = Callable[
    [ProgressCallback],
    JobResult,
]


class JobNotFoundError(LookupError):
    pass


class JobConflictError(RuntimeError):
    pass


class JobCapacityError(RuntimeError):
    pass


class JobUnavailableError(RuntimeError):
    pass

class JobExecutionError(RuntimeError):

    def __init__(
        self,
        message: str,
        result: JobResult | None = None,
    ):

        super().__init__(message)

        self.result = result


class BackgroundTaskManager:

    def __init__(
        self,
        storage_root: Path,
        max_active_jobs: int = 3,
    ):

        if max_active_jobs < 1:
            raise ValueError(
                "max_active_jobs must be at least 1."
            )

        self.storage_root = Path(
            storage_root
        ).resolve()

        self.max_active_jobs = max_active_jobs

        self._lock = Lock()

        self._jobs: dict[str, JobRecord] = {}

        self._pending: deque[
            tuple[str, JobRunner]
        ] = deque()

        self._draining = False

        self._closed = False

        # Restore persisted job records
        self._restore_jobs()

        # One worker for the entire application
        self._executor = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="devagent-worker",
        )

    def _get_job_path(
        self,
        job_id: str,
    ) -> Path:

        if not JOB_ID_PATTERN.fullmatch(job_id):
            raise JobNotFoundError(
                "Job not found."
            )

        return (
            self.storage_root
            / f"{job_id}.json"
        )

    def _save_job(
        self,
        job: JobRecord,
    ) -> None:

        self.storage_root.mkdir(
            parents=True,
            exist_ok=True,
        )

        path = self._get_job_path(
            job.job_id
        )

        temp_path = None

        try:

            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.storage_root,
                prefix=".job-",
                suffix=".tmp",
                delete=False,
            ) as temp_file:

                temp_path = Path(temp_file.name)

                temp_file.write(
                    job.model_dump_json(indent=2)
                )

                temp_file.flush()

                os.fsync(temp_file.fileno())

            os.replace(temp_path, path)

        finally:

            if temp_path is not None:
                temp_path.unlink(missing_ok=True)

    def _store_job(
        self,
        job: JobRecord,
    ) -> JobRecord:

        self._save_job(job)

        self._jobs[job.job_id] = job

        return job

    def _update_job(
        self,
        job_id: str,
        **changes,
    ) -> JobRecord:

        job = self._jobs[job_id]

        updated_job = job.model_copy(
            update={
                **changes,
                "updated_at": datetime.now(UTC),
            }
        )

        return self._store_job(updated_job)

    def _restore_jobs(self) -> None:

        for path in self.storage_root.glob(
            "job_*.json"
        ):

            if not JOB_ID_PATTERN.fullmatch(
                path.stem
            ):
                continue

            if path.is_symlink():
                raise RuntimeError(
                    "Invalid job storage record."
                )

            job = JobRecord.model_validate_json(
                path.read_text(encoding="utf-8")
            )

            if job.job_id != path.stem:
                raise RuntimeError(
                    "Invalid job storage record."
                )

            # Do not automatically restart unfinished jobs
            if job.status in ACTIVE_JOB_STATUSES:

                now = datetime.now(UTC)

                job = job.model_copy(
                    update={
                        "status": "interrupted",
                        "stage": "interrupted",
                        "message": (
                            "Execution was interrupted "
                            "by a backend restart."
                        ),
                        "error": "Backend restarted.",
                        "updated_at": now,
                        "finished_at": now,
                    }
                )

                self._save_job(job)

            self._jobs[job.job_id] = job

    def submit(
        self,
        owner: str,
        project_id: str,
        operation: JobOperation,
        runner: JobRunner,
    ) -> JobRecord:

        with self._lock:

            if self._closed:
                raise JobUnavailableError(
                    "Background task manager is closed."
                )

            active_jobs = [
                job
                for job in self._jobs.values()
                if job.status in ACTIVE_JOB_STATUSES
            ]

            # Prevent overlapping jobs for a project
            if any(
                job.project_id == project_id
                for job in active_jobs
            ):
                raise JobConflictError(
                    "This project already has an active job."
                )

            if len(active_jobs) >= self.max_active_jobs:
                raise JobCapacityError(
                    "Background task queue is full."
                )

            now = datetime.now(UTC)

            job = JobRecord(
                job_id=f"job_{uuid4().hex}",
                project_id=project_id,
                owner=owner,
                operation=operation,
                created_at=now,
                updated_at=now,
            )

            self._store_job(job)

            self._pending.append(
                (job.job_id, runner)
            )

            # Only one queue-draining worker
            if not self._draining:

                self._draining = True

                try:

                    self._executor.submit(
                        self._drain_queue
                    )

                except RuntimeError:

                    self._draining = False

                    self._pending.pop()

                    self._update_job(
                        job.job_id,
                        status="failed",
                        stage="failed",
                        message="Worker unavailable.",
                        error="Worker unavailable.",
                        finished_at=datetime.now(UTC),
                    )

                    raise JobUnavailableError(
                        "Background worker unavailable."
                    )

            return job

    def _drain_queue(self) -> None:

        while True:

            with self._lock:

                if not self._pending:

                    self._draining = False

                    return

                job_id, runner = (
                    self._pending.popleft()
                )

            self._execute_job(
                job_id=job_id,
                runner=runner,
            )

    def _execute_job(
        self,
        job_id: str,
        runner: JobRunner,
    ) -> None:

        try:

            with self._lock:

                job = self._jobs[job_id]

                if job.status != "queued":
                    return

                self._update_job(
                    job_id,
                    status="running",
                    stage="starting",
                    message="Execution started.",
                    started_at=datetime.now(UTC),
                )

            # Callback used by the executing agent
            def on_progress(
                stage: str,
                message: str,
            ) -> None:

                self.update_progress(
                    job_id=job_id,
                    stage=stage,
                    message=message,
                )

            # Execute outside the manager lock
            result = runner(on_progress)

            if not isinstance(result, JobResult):
                raise TypeError(
                    "Job runner must return JobResult."
                )

            with self._lock:

                self._update_job(
                    job_id,
                    status="completed",
                    stage="completed",
                    message="Execution completed.",
                    result=result,
                    finished_at=datetime.now(UTC),
                )

        except Exception as exc:

            logger.error(
                "Background job %s failed (%s)",
                job_id,
                type(exc).__name__,
            )

            with self._lock:

                changes = {
                    "status": "failed",
                    "stage": "failed",
                    "message": "Execution failed.",
                    "error": "Background execution failed.",
                    "finished_at": datetime.now(UTC),
                }

                if isinstance(exc, JobExecutionError):

                    changes["result"] = exc.result

                    changes["error"] = str(exc)

                    changes["message"] = str(exc)

                try:

                    self._update_job(
                        job_id,
                        **changes,
                    )

                except OSError:

                    # Keep failure visible in memory
                    # even if persistent storage fails.
                    self._jobs[job_id] = (
                        self._jobs[job_id].model_copy(
                            update={
                                **changes,
                                "updated_at": datetime.now(UTC),
                            }
                        )
                    )

                    logger.error(
                        "Unable to persist job %s",
                        job_id,
                    )

    def update_progress(
        self,
        job_id: str,
        stage: str,
        message: str,
    ) -> None:

        if not stage.strip():
            raise ValueError(
                "Progress stage is required."
            )

        with self._lock:

            job = self._jobs.get(job_id)

            if job is None:
                raise JobNotFoundError(
                    "Job not found."
                )

            if job.status != "running":
                return

            self._update_job(
                job_id,
                stage=stage[:80],
                message=message[:500],
            )

    def _get_owned_job(
        self,
        job_id: str,
        owner: str,
    ) -> JobRecord:

        job = self._jobs.get(job_id)

        if job is None or job.owner != owner:
            raise JobNotFoundError(
                "Job not found."
            )

        return job

    def get_job(
        self,
        job_id: str,
        owner: str,
    ) -> JobRecord:

        with self._lock:

            return self._get_owned_job(
                job_id=job_id,
                owner=owner,
            )

    def list_jobs(
        self,
        project_id: str,
        owner: str,
    ) -> list[JobRecord]:

        with self._lock:

            jobs = [
                job
                for job in self._jobs.values()
                if job.owner == owner
                and job.project_id == project_id
            ]

        return sorted(
            jobs,
            key=lambda job: (
                job.created_at,
                job.job_id,
            ),
            reverse=True,
        )

    def has_active_job(
        self,
        project_id: str,
    ) -> bool:

        with self._lock:

            return any(
                job.project_id == project_id
                and job.status in ACTIVE_JOB_STATUSES

                for job in self._jobs.values()
            )

    def cancel_job(
        self,
        job_id: str,
        owner: str,
    ) -> JobRecord:

        with self._lock:

            job = self._get_owned_job(
                job_id=job_id,
                owner=owner,
            )

            if job.status != "queued":
                raise JobConflictError(
                    "Only queued jobs can be cancelled."
                )

            cancelled_job = self._update_job(
                job_id,
                status="cancelled",
                stage="cancelled",
                message="Execution cancelled.",
                finished_at=datetime.now(UTC),
            )

            self._pending = deque(
                (pending_id, runner)

                for pending_id, runner
                in self._pending

                if pending_id != job_id
            )

            return cancelled_job

    def shutdown(self) -> None:

        try:

            with self._lock:

                self._closed = True

                # Cancel jobs that have not started
                for job in list(self._jobs.values()):

                    if job.status == "queued":

                        self._update_job(
                            job.job_id,
                            status="cancelled",
                            stage="cancelled",
                            message="Backend shutting down.",
                            finished_at=datetime.now(UTC),
                        )

                self._pending.clear()

        finally:

            # Allow running execution to finish
            self._executor.shutdown(
                wait=True,
                cancel_futures=True,
            )