from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from threading import Lock
from typing import Dict, Optional


class JobStatus(Enum):
    queued = "queued"
    processing = "processing"
    completed = "completed"
    failed = "failed"


@dataclass
class Job:
    job_id: str
    video_path: str
    audio_path: Optional[str]
    output_path: str
    target_language: Optional[str]
    status: JobStatus = JobStatus.queued
    error_message: Optional[str] = None


class JobStorage:
    def __init__(self) -> None:
        self._jobs: Dict[str, Job] = {}
        self._lock = Lock()

    def create_job(
        self,
        job_id: str,
        video_path: str,
        audio_path: Optional[str],
        output_path: str,
        target_language: Optional[str],
    ) -> None:
        with self._lock:
            self._jobs[job_id] = Job(
                job_id=job_id,
                video_path=video_path,
                audio_path=audio_path,
                output_path=output_path,
                target_language=target_language,
                status=JobStatus.queued,
            )

    def update_status(self, job_id: str, status: JobStatus) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is not None:
                job.status = status

    def fail_job(self, job_id: str, message: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is not None:
                job.status = JobStatus.failed
                job.error_message = message

    def get_job(self, job_id: str) -> Optional[Job]:
        with self._lock:
            return self._jobs.get(job_id)
