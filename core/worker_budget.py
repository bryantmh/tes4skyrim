"""Single source of truth for the pipeline's parallel-worker count.

Every parallel stage (export, import, mesh/hkx/audio/lod/script conversion) used
to compute its own worker count inline as ``max(1, (os.cpu_count() or 4) - N)``
with N wandering between 1 and 3 across modules. That made the degree of
parallelism impossible to control centrally — the GUI's worker selector, for
one, had nothing to talk to.

All of that now funnels through :func:`worker_count`.

Resolution order:

  1. ``TESCONV_WORKERS`` env var, if set to a positive integer, is the user's
     explicit choice and wins outright. The GUI sets it from its worker selector;
     it propagates to every child process and every ``multiprocessing`` worker
     because it lives in the environment.
  2. Otherwise the default: the logical CPUs less a quarter of them, 1 to 3
     (headroom for the UI / OS), floored at 1.

The result is always clamped to ``[1, cpu_total()]`` — a stage never runs more
workers than the machine has logical cores (or Windows allows), no matter what the env var says.
"""
import ctypes
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes

from core import spawn_guard

__all__ = ["worker_count", "cpu_total", "WORKERS_ENV_VAR", "MemoryGate", "free_commit_mb", "wait_for_commit", "free_memory_mb",
           "memory_workers", "memory_batches", "io_map"]

WORKERS_ENV_VAR = "TESCONV_WORKERS"

spawn_guard.install()


#: The most processes one pool may have: Windows waits on 63 handles at a time, and Python refuses a larger pool.
MAX_WORKERS = 61


def cpu_total() -> int:
    """The most workers this machine takes: its logical CPUs, up to MAX_WORKERS.

    See: docs/commentary/performance.md#many-core-pcs
    """
    return max(1, min(os.cpu_count() or 4, MAX_WORKERS))


def worker_count() -> int:
    """Number of parallel workers a pipeline stage should use.

    The user's ``TESCONV_WORKERS`` choice wins if set; otherwise the default is
    the logical CPUs less a quarter of them, 1 to 3. Always clamped to ``[1, cpu_total()]``.
    """
    total = cpu_total()

    override = os.environ.get(WORKERS_ENV_VAR, "").strip()
    if override:
        try:
            chosen = int(override)
        except ValueError:
            chosen = 0
        if chosen > 0:
            return max(1, min(chosen, total))

    cpus = os.cpu_count() or 4
    return max(1, min(cpus - min(3, max(1, cpus // 4)), total))


def io_map(fn, items) -> list:
    """`[fn(item) for item in items]` on `worker_count()` threads; per-file I/O only.

    See: docs/commentary/performance.md#small-file-io-runs-on-threads
    """
    with ThreadPoolExecutor(worker_count()) as pool:
        return list(pool.map(fn, items))


#: Commit a pool leaves free for everything else: below it, new tasks wait for running ones.
RESERVE_MB = 2048
#: Seconds the memory gate waits before looking at free commit again.
GATE_WAIT = 0.25


class _MemoryStatus(ctypes.Structure):
    """MEMORYSTATUSEX."""

    _fields_ = (("length", wintypes.DWORD), ("load", wintypes.DWORD), ("total", ctypes.c_uint64),
                ("avail", ctypes.c_uint64), ("total_page", ctypes.c_uint64), ("avail_page", ctypes.c_uint64),
                ("total_virtual", ctypes.c_uint64), ("avail_virtual", ctypes.c_uint64), ("extended", ctypes.c_uint64))


def _free_mb(field: str) -> float:
    """MEMORYSTATUSEX `field` in MB (infinite where Windows can't say)."""
    status = _MemoryStatus()
    status.length = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return float("inf")
    return getattr(status, field) / 2 ** 20


def free_memory_mb() -> float:
    """Physical memory free now, in MB (profiling only; the throttle looks at commit)."""
    return _free_mb("avail")


def free_commit_mb() -> float:
    """Commit (RAM plus page file, less what is already committed) free now, in MB."""
    return _free_mb("avail_page")


def wait_for_commit(need_mb: float) -> None:
    """Wait until `need_mb` of commit is free, saying so once.

    See: docs/commentary/headless_testing.md#a-game-needs-free-commit
    """
    if (free := free_commit_mb()) < need_mb:
        print(f"Memory: waiting for {need_mb / 1024:.1f} GB of free commit (now {free / 1024:.1f} GB)", flush=True)
    while free_commit_mb() < need_mb:
        time.sleep(GATE_WAIT)


def memory_workers(workers: int, per_worker_mb: float) -> int:
    """`workers`, fewer when free commit less RESERVE_MB can't hold that many at `per_worker_mb` each (never 0).

    Prints one line when it lowers the count.
    """
    free = free_commit_mb()
    room = (free - RESERVE_MB) / per_worker_mb
    capped = max(1, min(workers, int(room))) if room != float("inf") else workers
    if capped < workers:
        print(f"  Memory: {capped} of {workers} workers (commit free {free / 1024:.1f} GB)")
    return capped


#: Tasks per worker a pool capped by memory runs before free commit is measured again.
REGROW_TASKS_PER_WORKER = 20


def memory_batches(tasks, workers: int, per_worker_mb: float):
    """Yield (pool size, task list): all at once at full size; while free commit caps the pool, a short batch at
    the capped size, measured again before the next, so the pool climbs back as commit frees.

    See: docs/commentary/performance.md#memory-gate
    """
    pending = list(tasks)
    start = 0
    while start < len(pending):
        size = memory_workers(workers, per_worker_mb)
        end = len(pending) if size >= workers else start + size * REGROW_TASKS_PER_WORKER
        yield size, pending[start:end]
        start = end


class MemoryGate:
    """Feeds a pool its tasks only while free commit stays above RESERVE_MB (at least one task always runs),
    so a machine short of commit runs fewer at once and catches up when it frees. Call `done` per result.
    Prints once when it first holds a task and a summary at the end.

    See: docs/commentary/performance.md#memory-gate
    """

    def __init__(self, tasks):
        """Gate `tasks` (any iterable)."""
        self.tasks = tasks
        self.running = 0
        self.held = 0
        self.lock = threading.Lock()

    def _hold(self) -> None:
        """Wait while commit is short and a task is running, reporting the first hold."""
        while self.running > 0 and (free := free_commit_mb()) < RESERVE_MB:
            if not self.held:
                print(f"  Memory: holding tasks (commit free {free / 1024:.1f} GB)")
            self.held += 1
            time.sleep(GATE_WAIT)

    def __iter__(self):
        """Each task, once commit allows (runs on the pool's task-feeding thread)."""
        for task in self.tasks:
            self._hold()
            with self.lock:
                self.running += 1
            yield task
        if self.held:
            print(f"  Memory: held tasks for {self.held * GATE_WAIT:.0f} s in total")

    def done(self) -> None:
        """One task's result arrived."""
        with self.lock:
            self.running -= 1
