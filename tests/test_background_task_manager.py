import time

from datetime import UTC, datetime
from threading import Event

import pytest

from app.api.background_task_manager import (
    BackgroundTaskManager,
    JobCapacityError,
    JobConflictError,
    JobNotFoundError,
)

from app.api.schemas import (
    JobRecord,
    JobResult,
)


@pytest.fixture
def manager(tmp_path):

    service = BackgroundTaskManager(
        storage_root=tmp_path / "jobs",
        max_active_jobs=3,
    )

    try:

        yield service

    finally:

        service.shutdown()


def successful_runner(on_progress):

    on_progress(
        "coding",
        "Generating website.",
    )

    return JobResult(
        workspace_id="project_test",
        runtime_task_id="task_test",
        summary="Website generated successfully.",
    )


def blocking_runner(started, release):

    def runner(on_progress):

        on_progress(
            "coding",
            "Generating website.",
        )

        started.set()

        if not release.wait(timeout=5):
            raise TimeoutError(
                "Test worker timed out."
            )

        return JobResult(
            summary="Execution completed.",
        )

    return runner


def wait_for_status(
    manager,
    job_id,
    expected_status,
    timeout=5,
):

    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:

        job = manager.get_job(
            job_id=job_id,
            owner="admin",
        )

        if job.status == expected_status:
            return job

        time.sleep(0.01)

    pytest.fail(
        f"Job did not reach {expected_status}."
    )


def test_submit_and_complete_job(manager):

    job = manager.submit(
        owner="admin",
        project_id="proj_1",
        operation="generate",
        runner=successful_runner,
    )

    assert job.status == "queued"

    completed_job = wait_for_status(
        manager,
        job.job_id,
        "completed",
    )

    assert completed_job.result is not None

    assert (
        completed_job.result.workspace_id
        == "project_test"
    )

    assert completed_job.started_at is not None

    assert completed_job.finished_at is not None


def test_job_progress_tracking(manager):

    started = Event()
    release = Event()

    try:

        job = manager.submit(
            owner="admin",
            project_id="proj_1",
            operation="generate",
            runner=blocking_runner(
                started,
                release,
            ),
        )

        assert started.wait(timeout=3)

        running_job = manager.get_job(
            job_id=job.job_id,
            owner="admin",
        )

        assert running_job.status == "running"

        assert running_job.stage == "coding"

        assert (
            running_job.message
            == "Generating website."
        )

    finally:

        release.set()


def test_single_worker_execution(manager):

    started = Event()
    release = Event()

    try:

        first = manager.submit(
            owner="admin",
            project_id="proj_1",
            operation="generate",
            runner=blocking_runner(
                started,
                release,
            ),
        )

        assert started.wait(timeout=3)

        second = manager.submit(
            owner="admin",
            project_id="proj_2",
            operation="generate",
            runner=successful_runner,
        )

        assert manager.get_job(
            first.job_id,
            "admin",
        ).status == "running"

        assert manager.get_job(
            second.job_id,
            "admin",
        ).status == "queued"

        release.set()

        wait_for_status(
            manager,
            first.job_id,
            "completed",
        )

        wait_for_status(
            manager,
            second.job_id,
            "completed",
        )

    finally:

        release.set()


def test_duplicate_project_job_rejected(manager):

    started = Event()
    release = Event()

    try:

        manager.submit(
            owner="admin",
            project_id="proj_1",
            operation="generate",
            runner=blocking_runner(
                started,
                release,
            ),
        )

        assert started.wait(timeout=3)

        with pytest.raises(JobConflictError):

            manager.submit(
                owner="admin",
                project_id="proj_1",
                operation="modify",
                runner=successful_runner,
            )

    finally:

        release.set()


def test_queue_capacity_limit(manager):

    started = Event()
    release = Event()

    try:

        manager.submit(
            owner="admin",
            project_id="proj_1",
            operation="generate",
            runner=blocking_runner(
                started,
                release,
            ),
        )

        assert started.wait(timeout=3)

        for project_id in ["proj_2", "proj_3"]:

            manager.submit(
                owner="admin",
                project_id=project_id,
                operation="generate",
                runner=successful_runner,
            )

        with pytest.raises(JobCapacityError):

            manager.submit(
                owner="admin",
                project_id="proj_4",
                operation="generate",
                runner=successful_runner,
            )

    finally:

        release.set()


def test_job_failure(manager):

    def failing_runner(on_progress):

        raise RuntimeError(
            "Simulated execution failure."
        )

    job = manager.submit(
        owner="admin",
        project_id="proj_1",
        operation="generate",
        runner=failing_runner,
    )

    failed_job = wait_for_status(
        manager,
        job.job_id,
        "failed",
    )

    assert failed_job.error is not None

    assert failed_job.finished_at is not None

    assert failed_job.result is None


def test_cancel_queued_job(manager):

    started = Event()
    release = Event()
    cancelled_runner_started = Event()

    def second_runner(on_progress):

        cancelled_runner_started.set()

        return JobResult()

    try:

        first = manager.submit(
            owner="admin",
            project_id="proj_1",
            operation="generate",
            runner=blocking_runner(
                started,
                release,
            ),
        )

        assert started.wait(timeout=3)

        second = manager.submit(
            owner="admin",
            project_id="proj_2",
            operation="generate",
            runner=second_runner,
        )

        cancelled = manager.cancel_job(
            job_id=second.job_id,
            owner="admin",
        )

        assert cancelled.status == "cancelled"

        # The cancelled job must never execute
        release.set()

        wait_for_status(
            manager,
            first.job_id,
            "completed",
        )

        manager.shutdown()

        assert not cancelled_runner_started.is_set()

    finally:

        release.set()


def test_running_job_cannot_be_cancelled(manager):

    started = Event()
    release = Event()

    try:

        job = manager.submit(
            owner="admin",
            project_id="proj_1",
            operation="generate",
            runner=blocking_runner(
                started,
                release,
            ),
        )

        assert started.wait(timeout=3)

        with pytest.raises(JobConflictError):

            manager.cancel_job(
                job_id=job.job_id,
                owner="admin",
            )

    finally:

        release.set()


def test_job_ownership(manager):

    job = manager.submit(
        owner="admin",
        project_id="proj_1",
        operation="generate",
        runner=successful_runner,
    )

    with pytest.raises(JobNotFoundError):

        manager.get_job(
            job_id=job.job_id,
            owner="another-user",
        )


def test_job_persistence_after_restart(manager):

    job = manager.submit(
        owner="admin",
        project_id="proj_1",
        operation="generate",
        runner=successful_runner,
    )

    completed = wait_for_status(
        manager,
        job.job_id,
        "completed",
    )

    manager.shutdown()

    restored = BackgroundTaskManager(
        storage_root=manager.storage_root,
    )

    try:

        restored_job = restored.get_job(
            job_id=job.job_id,
            owner="admin",
        )

        assert restored_job == completed

    finally:

        restored.shutdown()


def test_unfinished_job_recovery(tmp_path):

    storage_root = tmp_path / "jobs"

    storage_root.mkdir()

    now = datetime.now(UTC)

    job = JobRecord(
        job_id="job_" + "1" * 32,
        owner="admin",
        project_id="proj_1",
        operation="generate",
        status="running",
        stage="coding",
        created_at=now,
        updated_at=now,
        started_at=now,
    )

    path = (
        storage_root
        / f"{job.job_id}.json"
    )

    path.write_text(
        job.model_dump_json(),
        encoding="utf-8",
    )

    manager = BackgroundTaskManager(
        storage_root=storage_root,
    )

    try:

        recovered = manager.get_job(
            job_id=job.job_id,
            owner="admin",
        )

        assert recovered.status == "interrupted"

        assert recovered.finished_at is not None

        assert not manager.has_active_job("proj_1")

    finally:

        manager.shutdown()