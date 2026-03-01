from __future__ import annotations

import subprocess
import threading
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional


@dataclass
class JobRecord:
    job_id: str
    name: str
    cwd: Path
    command: List[str]
    status: str = "queued"
    created_at: str = ""
    started_at: Optional[str] = None
    ended_at: Optional[str] = None
    return_code: Optional[int] = None
    log_path: str = ""
    error: str = ""
    future: Optional[Future] = None


class LocalJobRunner:
    def __init__(self, max_workers: int = 2):
        self.max_workers = max(1, int(max_workers))
        self._lock = threading.Lock()
        self._executor: Optional[ThreadPoolExecutor] = None
        self._jobs: Dict[str, JobRecord] = {}
        self._running = False

    def set_max_workers(self, value: int):
        with self._lock:
            self.max_workers = max(1, int(value))

    def queue_job(self, name: str, command: List[str], cwd: Path) -> str:
        job_id = uuid.uuid4().hex[:10]
        now = datetime.now().isoformat(timespec="seconds")
        record = JobRecord(
            job_id=job_id,
            name=name,
            cwd=Path(cwd),
            command=[str(item) for item in command],
            created_at=now,
            log_path=str(Path(cwd) / "job.log"),
        )

        with self._lock:
            self._jobs[job_id] = record
            if self._running and self._executor is not None:
                self._submit_job_locked(record)
        return job_id

    def start(self):
        with self._lock:
            if self._running:
                return
            self._executor = ThreadPoolExecutor(max_workers=self.max_workers, thread_name_prefix="poly-job")
            self._running = True
            for record in self._jobs.values():
                if record.status == "queued" and record.future is None:
                    self._submit_job_locked(record)

    def stop(self):
        with self._lock:
            self._running = False
            executor = self._executor
            self._executor = None
            for record in self._jobs.values():
                if record.status == "queued" and record.future is None:
                    record.status = "cancelled"
                    record.ended_at = datetime.now().isoformat(timespec="seconds")
        if executor is not None:
            executor.shutdown(wait=False, cancel_futures=True)

    def is_running(self) -> bool:
        with self._lock:
            return self._running

    def get_jobs_snapshot(self) -> List[dict]:
        with self._lock:
            items = list(self._jobs.values())

        items.sort(key=lambda x: x.created_at)
        return [
            {
                "job_id": item.job_id,
                "name": item.name,
                "status": item.status,
                "created_at": item.created_at,
                "started_at": item.started_at,
                "ended_at": item.ended_at,
                "return_code": item.return_code,
                "cwd": str(item.cwd),
                "log_path": item.log_path,
                "error": item.error,
            }
            for item in items
        ]

    def _submit_job_locked(self, record: JobRecord):
        if self._executor is None:
            return
        record.future = self._executor.submit(self._run_job, record)

    def _run_job(self, record: JobRecord):
        with self._lock:
            record.status = "running"
            record.started_at = datetime.now().isoformat(timespec="seconds")

        log_file = Path(record.log_path)
        log_file.parent.mkdir(parents=True, exist_ok=True)

        try:
            with log_file.open("w", encoding="utf-8") as logf:
                logf.write(f"Job: {record.name}\n")
                logf.write(f"Command: {' '.join(record.command)}\n")
                logf.write(f"Working directory: {record.cwd}\n\n")

                process = subprocess.Popen(
                    record.command,
                    cwd=str(record.cwd),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                )

                assert process.stdout is not None
                for line in process.stdout:
                    logf.write(line)

                code = process.wait()

            with self._lock:
                record.return_code = code
                record.ended_at = datetime.now().isoformat(timespec="seconds")
                if code == 0:
                    record.status = "success"
                else:
                    record.status = "failed"
                    record.error = f"Process exited with code {code}"

        except Exception as exc:
            with self._lock:
                record.return_code = -1
                record.status = "failed"
                record.error = str(exc)
                record.ended_at = datetime.now().isoformat(timespec="seconds")
