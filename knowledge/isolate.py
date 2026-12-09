"""Running untrusted parsers in worker processes with time and memory limits.

A document is untrusted input. A malformed or hostile PDF can make a parser
loop for hours, allocate until the machine swaps, or crash the interpreter.
None of those raise an exception the build could catch, so a single bad
file would stop or kill the whole build.

:func:`run_limited` sends one parse to a worker process. When the worker
takes longer than the time limit it is killed; when it allocates past the
memory limit its allocation fails (Linux enforces ``RLIMIT_AS``; macOS does
not, so there only the time limit applies); when it dies, the caller sees
that. Each case becomes a :class:`~knowledge.exceptions.FetchError` with
reason ``timeout``, ``memory``, or ``crash``, and the build skips that
document and carries on.

Workers are plain ``python -m knowledge.isolate`` processes talking over
pipes, not :mod:`multiprocessing` children: those re-import the caller's
``__main__`` module, which would re-run a user's script that lacks an
``if __name__ == "__main__"`` guard. A worker is reused for many documents
(parsers stay imported), replaced when it is killed or fails, and retired
after :data:`MAX_JOBS` documents so leaks in a parser cannot accumulate.
"""

from __future__ import annotations

import atexit
import os
import pickle
import struct
import subprocess
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import IO, Any

from knowledge.exceptions import FetchError

#: Seconds a killed worker gets to exit, and a finished one to answer.
GRACE = 5.0
#: Documents a worker parses before it is replaced by a fresh one.
MAX_JOBS = 100
HEADER = struct.Struct("!Q")


@dataclass(frozen=True)
class Limits:
    """Per-document limits for reading untrusted documents.

    Attributes:
        timeout: Seconds one document may take to parse; 0 for no limit.
        memory: MiB of address space the parser may use; 0 for no limit.
            Enforced on Linux only.
    """

    timeout: float = 120.0
    memory: int = 2048

    @property
    def isolated(self) -> bool:
        """Whether parsing runs in a worker process (any limit is set)."""
        return self.timeout > 0 or self.memory > 0


#: The defaults used when no limits are given.
DEFAULT_LIMITS = Limits()
#: Parse in this process, with no limits (for trusted input and debugging).
NO_LIMITS = Limits(timeout=0, memory=0)


class Worker:
    """One worker process and the pipes to it."""

    def __init__(self, memory: int) -> None:
        """Starts a worker.

        Args:
            memory: Its address-space limit in MiB; 0 for none.
        """
        self.memory = memory
        self.jobs = 0
        env = dict(os.environ)
        # The worker must import the same code as this process, including
        # test or script directories on sys.path.
        env["PYTHONPATH"] = os.pathsep.join(path for path in sys.path if path)
        self.process = subprocess.Popen(
            [sys.executable, "-m", "knowledge.isolate", str(memory)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=env,
        )

    def call(
        self, function: Callable[..., Any], args: tuple[Any, ...], timeout: float | None
    ) -> tuple[bool, tuple[str, Any] | None]:
        """Sends one job and waits for the answer.

        Returns:
            Whether the time limit passed first, and the answer (None when
            the limit passed or the worker died without answering).
        """
        self.jobs += 1
        assert self.process.stdin is not None and self.process.stdout is not None
        try:
            send(self.process.stdin, (function, args))
        except (BrokenPipeError, OSError):
            return False, None
        answer: list[tuple[str, Any] | None] = []
        reader = threading.Thread(
            target=lambda: answer.append(receive(self.process.stdout)),  # type: ignore[arg-type]
            daemon=True,
        )
        reader.start()
        reader.join(timeout)
        if reader.is_alive():
            return True, None
        return False, answer[0] if answer else None

    def stop(self) -> int | None:
        """Kills the worker and returns its exit code."""
        if self.process.poll() is None:
            self.process.kill()
        try:
            return self.process.wait(GRACE)
        except subprocess.TimeoutExpired:
            return None

    def exit_code(self) -> int | None:
        """The worker's exit code, waiting briefly for a dying worker."""
        try:
            return self.process.wait(GRACE)
        except subprocess.TimeoutExpired:
            return None

    @property
    def alive(self) -> bool:
        """Whether the worker process is still running."""
        return self.process.poll() is None


class Pool:
    """Idle workers, shared by the threads of this process."""

    def __init__(self) -> None:
        """Starts empty; workers start on first use."""
        self.lock = threading.Lock()
        self.idle: list[Worker] = []

    def take(self, memory: int) -> Worker:
        """An idle worker with this memory limit, or a new one."""
        with self.lock:
            for worker in self.idle:
                if worker.memory == memory and worker.alive:
                    self.idle.remove(worker)
                    return worker
        return Worker(memory)

    def give(self, worker: Worker) -> None:
        """Returns a healthy worker, or retires it after :data:`MAX_JOBS`."""
        if worker.jobs >= MAX_JOBS or not worker.alive:
            worker.stop()
            return
        with self.lock:
            self.idle.append(worker)

    def close(self) -> None:
        """Stops every idle worker."""
        with self.lock:
            workers, self.idle = self.idle, []
        for worker in workers:
            worker.stop()


POOL = Pool()
atexit.register(POOL.close)


def run_limited[T](
    function: Callable[..., T], args: tuple[Any, ...], limits: Limits, location: str
) -> T:
    """Calls ``function(*args)`` within the limits.

    ``function`` must be importable by name (a module-level function), and
    its arguments and result picklable.

    Args:
        function: The parse to run.
        args: Its arguments.
        limits: Time and memory limits; with none set, it runs in-process.
        location: The document, named in errors.

    Returns:
        The function's result.

    Raises:
        FetchError: The function's own FetchError; or one with reason
            ``timeout``, ``memory``, or ``crash`` when a limit was hit or the
            worker died.
    """
    if not limits.isolated:
        return function(*args)
    worker = POOL.take(limits.memory)
    try:
        timed_out, message = worker.call(function, args, limits.timeout or None)
    except BaseException:
        worker.stop()
        raise
    if timed_out:
        worker.stop()
        raise FetchError(f"{location}: reading took longer than {limits.timeout:g} s", "timeout")
    if message is None:
        code = worker.exit_code()
        worker.stop()
        raise FetchError(f"{location}: the reader process died (exit code {code})", "crash")
    kind, value = message
    if kind == "ok":
        POOL.give(worker)
        return value  # type: ignore[no-any-return]
    if kind == "error":
        POOL.give(worker)
        raise value
    worker.stop()  # after running out of memory or failing, its state is suspect
    if kind == "memory":
        raise FetchError(
            f"{location}: reading needed more than {limits.memory} MiB of memory", "memory"
        )
    raise FetchError(f"{location}: the reader failed: {value}", "crash")


def send(stream: IO[bytes], value: Any) -> None:
    """Writes one length-prefixed pickled value."""
    payload = pickle.dumps(value, protocol=pickle.HIGHEST_PROTOCOL)
    stream.write(HEADER.pack(len(payload)) + payload)
    stream.flush()


def receive(stream: IO[bytes]) -> Any:
    """Reads one length-prefixed pickled value; None at end of stream."""
    header = stream.read(HEADER.size)
    if len(header) < HEADER.size:
        return None
    (size,) = HEADER.unpack(header)
    payload = stream.read(size)
    if len(payload) < size:
        return None
    return pickle.loads(payload)


def limit_memory(mebibytes: int) -> bool:
    """Caps this process's address space.

    Args:
        mebibytes: The cap.

    Returns:
        Whether the operating system enforces it (Linux does; macOS accepts
        or rejects the call but does not enforce it).
    """
    if sys.platform == "win32":
        return False
    import resource

    limit = mebibytes * 1024 * 1024
    try:
        _, hard = resource.getrlimit(resource.RLIMIT_AS)
        if hard != resource.RLIM_INFINITY:
            limit = min(limit, hard)
        resource.setrlimit(resource.RLIMIT_AS, (limit, hard))
    except (ValueError, OSError):
        return False
    return sys.platform.startswith("linux")


def serve(memory: int) -> None:
    """The worker loop: runs jobs from stdin, answers on stdout, until EOF.

    Args:
        memory: Address-space limit in MiB; 0 for none.
    """
    if memory > 0:
        limit_memory(memory)
    jobs, answers = sys.stdin.buffer, sys.stdout.buffer
    sys.stdout = sys.stderr  # a stray print must not corrupt the answers
    while True:
        job = receive(jobs)
        if job is None:
            return
        function, args = job
        try:
            answer: tuple[str, Any] = ("ok", function(*args))
        except FetchError as error:
            answer = ("error", error)
        except MemoryError:
            answer = ("memory", None)
        except BaseException as error:  # noqa: BLE001 - every failure goes to the caller
            answer = ("failure", f"{type(error).__name__}: {error}"[:300])
        try:
            send(answers, answer)
        except MemoryError:
            send(answers, ("memory", None))
        if answer[0] in ("memory", "failure"):
            return


if __name__ == "__main__":
    serve(int(sys.argv[1]) if len(sys.argv) > 1 else 0)
