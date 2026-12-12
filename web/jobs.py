"""Background jobs with progress the UI polls.

A job runs one function in a thread. The function receives a ``report``
callback ``report(done, total, message, **extra)``; the latest report, the
result and any error are kept for GET /api/jobs/{id}.
"""
from __future__ import annotations

import threading
import time
import traceback
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional

from app.src.io.run_logger import log_error


@dataclass
class Job:
    id: str
    kind: str
    state: str = "running"            # running | done | error
    done: int = 0
    total: int = 0
    message: str = ""
    extra: Dict[str, Any] = field(default_factory=dict)
    result: Any = None
    error: Optional[str] = None
    started: float = field(default_factory=time.time)
    finished: Optional[float] = None

    def view(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "state": self.state,
            "done": self.done,
            "total": self.total,
            "message": self.message,
            "extra": self.extra,
            "error": self.error,
            "elapsed": round((self.finished or time.time()) - self.started, 1),
            "result": self.result if self.state == "done" and _small(self.result) else None,
        }


def _small(value: Any) -> bool:
    return value is None or isinstance(value, (str, int, float, bool, dict, list))


_JOBS: Dict[str, Job] = {}
_LOCK = threading.Lock()


def start(kind: str, fn: Callable[[Callable[..., None]], Any]) -> Job:
    job = Job(id=uuid.uuid4().hex[:12], kind=kind)

    def report(done: int, total: int, message: str = "", **extra: Any) -> None:
        job.done, job.total, job.message = done, total, message
        if extra:
            job.extra.update(extra)

    def runner() -> None:
        try:
            job.result = fn(report)
            job.state = "done"
        except Exception as exc:  # shown to the user; the full trace goes to the log
            log_error(f"background job {kind}", exc)
            job.error = str(exc) or exc.__class__.__name__
            job.extra["trace"] = traceback.format_exc(limit=4)
            job.state = "error"
        finally:
            job.finished = time.time()

    with _LOCK:
        _JOBS[job.id] = job
    threading.Thread(target=runner, name=f"viralift-{kind}", daemon=True).start()
    return job


def get(job_id: str) -> Optional[Job]:
    return _JOBS.get(job_id)
