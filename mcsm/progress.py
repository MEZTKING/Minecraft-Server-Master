"""Progress and cancelling for long jobs (the app's loading bar and its Cancel button).

Long loops call :func:`report` (``done`` of ``total``, and what is happening). Nothing happens unless a
job set a :class:`Job` for the current thread (the app does, for each background job): then the report
reaches it, and once the owner pressed Cancel the next report (or :func:`check`) raises
:class:`Cancelled`.

Subprocesses (``ffmpeg``, ``yt-dlp``, ``7z``, etc.) run through :func:`run_cancellable` register on
the active :class:`Job` (or optional ``cancel_event``) so pressing **Cancel** terminates them
**immediately** rather than waiting for the current encode/download to finish.

:class:`Cancelled` is a ``BaseException`` (like ``KeyboardInterrupt``), so the many "skip a bad file and
carry on" handlers (``except Exception``) don't swallow it.
"""

from __future__ import annotations

import os
import subprocess
import threading
import time
from typing import Callable

_local = threading.local()


class Cancelled(BaseException):
    """The owner cancelled the job."""


class Job:
    """One job's progress (read by the app), its cancel flag, and any live child processes."""

    def __init__(self, on_report: Callable[[int | None, int | None, str], None] | None = None,
                 min_interval: float = 0.1):
        self.cancelled = threading.Event()
        self.on_report = on_report
        self.min_interval = min_interval
        self._last = 0.0
        self.done: int | None = None
        self.total: int | None = None
        self.text = ""
        self._proc_lock = threading.Lock()
        self._procs: set[subprocess.Popen] = set()

    def track_proc(self, proc: subprocess.Popen) -> None:
        with self._proc_lock:
            self._procs.add(proc)
        if self.cancelled.is_set():
            _kill_proc(proc)

    def untrack_proc(self, proc: subprocess.Popen) -> None:
        with self._proc_lock:
            self._procs.discard(proc)

    def cancel(self) -> None:
        self.cancelled.set()
        with self._proc_lock:
            procs = list(self._procs)
        for p in procs:
            _kill_proc(p)

    def report(self, done: int | None, total: int | None, text: str = "") -> None:
        if self.cancelled.is_set():
            raise Cancelled()
        self.done, self.total = done, total
        if text:
            self.text = text
        now = time.monotonic()
        last_one = total is not None and done is not None and done >= total
        if self.on_report and (now - self._last >= self.min_interval or last_one):
            self._last = now
            self.on_report(done, total, self.text)


def _kill_proc(proc: subprocess.Popen) -> None:
    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=1.5)
            except subprocess.TimeoutExpired:
                proc.kill()
    except Exception:
        pass


def current() -> Job | None:
    return getattr(_local, "job", None)


def set_job(job: Job | None) -> None:
    """Make *job* receive this thread's reports (None: stop)."""
    _local.job = job


def report(done: int | None = None, total: int | None = None, text: str = "") -> None:
    """Progress of the current job (no job: nothing). Raises :class:`Cancelled` after Cancel."""
    job = current()
    if job is not None:
        job.report(done, total, text)


def check(cancel_event: threading.Event | None = None) -> None:
    """Raise :class:`Cancelled` if the current job or *cancel_event* was cancelled."""
    if cancel_event is not None and cancel_event.is_set():
        raise Cancelled()
    job = current()
    if job is not None and job.cancelled.is_set():
        raise Cancelled()


def is_cancelled(cancel_event: threading.Event | None = None) -> bool:
    if cancel_event is not None and cancel_event.is_set():
        return True
    job = current()
    return bool(job is not None and job.cancelled.is_set())


def run_cancellable(
    cmd: list[str],
    *,
    timeout: float | None = None,
    cancel_event: threading.Event | None = None,
    capture_output: bool = True,
    text: bool = True,
    creationflags: int = 0,
    cwd: str | None = None,
) -> subprocess.CompletedProcess:
    """Run subprocess *cmd* like ``subprocess.run``, terminating it immediately if cancelled."""
    check(cancel_event)
    kwargs: dict = {"cwd": cwd}
    if os.name == "nt" and creationflags:
        kwargs["creationflags"] = creationflags
    if capture_output:
        kwargs["stdout"] = subprocess.PIPE
        kwargs["stderr"] = subprocess.PIPE
    if text:
        kwargs["text"] = True
        kwargs["encoding"] = "utf-8"
        kwargs["errors"] = "replace"

    proc = subprocess.Popen(cmd, **kwargs)
    job = current()
    if job is not None:
        job.track_proc(proc)

    # Drain stdout/stderr on helper threads so pipes never deadlock while polling cancel
    out_buf: list[str | bytes] = []
    err_buf: list[str | bytes] = []

    def _drain(stream, bucket):
        try:
            if stream is not None:
                bucket.append(stream.read())
        except Exception:
            pass
        finally:
            try:
                if stream is not None:
                    stream.close()
            except Exception:
                pass

    t_out = threading.Thread(target=_drain, args=(proc.stdout, out_buf), daemon=True) if capture_output else None
    t_err = threading.Thread(target=_drain, args=(proc.stderr, err_buf), daemon=True) if capture_output else None
    if t_out:
        t_out.start()
    if t_err:
        t_err.start()

    start_t = time.monotonic()
    try:
        while True:
            rc = proc.poll()
            if rc is not None:
                break
            if is_cancelled(cancel_event):
                _kill_proc(proc)
                raise Cancelled()
            if timeout is not None and (time.monotonic() - start_t) > timeout:
                _kill_proc(proc)
                raise subprocess.TimeoutExpired(cmd, timeout)
            time.sleep(0.08)
        # If Job.cancel() terminated the process from another thread right before poll() saw rc != None,
        # raise Cancelled instead of surfacing a spurious non-zero exit code.
        check(cancel_event)
    finally:
        if job is not None:
            job.untrack_proc(proc)
        if t_out:
            t_out.join(timeout=1.5)
        if t_err:
            t_err.join(timeout=1.5)
        for st in (proc.stdout, proc.stderr):
            try:
                if st is not None:
                    st.close()
            except Exception:
                pass

    empty = "" if text else b""
    stdout_val = out_buf[0] if out_buf else empty
    stderr_val = err_buf[0] if err_buf else empty
    return subprocess.CompletedProcess(cmd, proc.returncode, stdout_val, stderr_val)
