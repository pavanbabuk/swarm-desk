"""
Watchdog — auto-restart the main office loop on crash with exponential backoff.

Usage:
    from watchdog import Watchdog
    watchdog = Watchdog(
        command=["python3", "-m", "uvicorn", "app:app", "--port", "8090"],
        max_restarts=10,
        window_seconds=600,
        base_delay=1.0,
        max_delay=32.0,
        log_path=Path("logs/watchdog.log"),
    )
    watchdog.start()

# In app.py main(): wrap the event loop execution with watchdog.start()
"""

import asyncio, signal, time, subprocess, logging
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Callable


class Watchdog:
    """
    Watches a subprocess (the main office loop) and restarts it on crash.
    Exponential backoff: 1s, 2s, 4s, 8s, 16s, 32s, capped at max_delay.
    Max 10 restarts in 10 minutes (window_seconds).
    Logs to logs/watchdog.log.
    """

    def __init__(
        self,
        command: List[str],
        max_restarts: int = 10,
        window_seconds: int = 600,
        base_delay: float = 1.0,
        max_delay: float = 32.0,
        log_path: Path = Path("logs/watchdog.log"),
        check_interval: float = 1.0,
    ):
        self.command = command
        self.max_restarts = max_restarts
        self.window_seconds = window_seconds
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.log_path = log_path
        self.check_interval = check_interval

        self._process: Optional[subprocess.Popen] = None
        self._restart_times: deque[float] = deque()
        self._restart_count = 0
        self._stopping = False
        self._task: Optional[asyncio.Task] = None

        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(
            filename=self.log_path,
            level=logging.INFO,
            format="%(asctime)s [watchdog] %(message)s",
        )
        self.logger = logging.getLogger(__name__)

    def _log(self, msg: str, level: int = logging.INFO):
        self.logger.log(level, msg)
        print(f"[watchdog] {msg}")

    def _should_restart(self) -> bool:
        """Check if we've exceeded max restarts in the window."""
        now = time.time()
        # Prune old restarts outside window
        while self._restart_times and now - self._restart_times[0] > self.window_seconds:
            self._restart_times.popleft()
        return len(self._restart_times) < self.max_restarts

    def _next_delay(self) -> float:
        """Exponential backoff capped at max_delay."""
        delay = self.base_delay * (2 ** len(self._restart_times))
        return min(delay, self.max_delay)

    async def _monitor(self):
        """Main monitoring loop."""
        self._log("Watchdog started")
        while not self._stopping:
            if self._process is None:
                if not self._should_restart():
                    self._log(f"Max restarts ({self.max_restarts}) in {self.window_seconds}s exceeded", logging.ERROR)
                    break

                delay = self._next_delay()
                if delay > 0:
                    self._log(f"Restarting in {delay:.1f}s (attempt {len(self._restart_times) + 1})")
                    await asyncio.sleep(delay)

                self._start_process()
            else:
                # Check if process exited
                ret = self._process.poll()
                if ret is not None:
                    self._log(f"Process exited with code {ret}", logging.WARNING)
                    self._restart_times.append(time.time())
                    self._restart_count += 1
                    self._process = None
                else:
                    await asyncio.sleep(self.check_interval)

        self._log("Watchdog stopping")

    def _start_process(self):
        """Start the subprocess."""
        self._log(f"Starting: {' '.join(self.command)}")
        self._process = subprocess.Popen(
            self.command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        # Optional: log stdout/stderr in background
        asyncio.create_task(self._pipe_log(self._process.stdout, logging.INFO))
        asyncio.create_task(self._pipe_log(self._process.stderr, logging.ERROR))

    async def _pipe_log(self, pipe, level: int):
        """Pipe subprocess output to logger (sync file → async loop)."""
        if pipe:
            loop = asyncio.get_event_loop()
            while True:
                line = await loop.run_in_executor(None, pipe.readline)
                if not line:
                    break
                self._log(line.rstrip(), level)

    async def start(self):
        """Run the watchdog loop (blocks until stop)."""
        self._task = asyncio.create_task(self._monitor())
        await self._task

    def stop(self):
        """Stop the watchdog and terminate the child process."""
        self._stopping = True
        if self._process:
            self._process.terminate()
            try:
                self._process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._process.kill()
        if self._task:
            self._task.cancel()