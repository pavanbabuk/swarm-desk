"""State store — per-second JSON snapshots with 1-hour rolling window."""

import asyncio, json, time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


class StateStore:
    """Rolling 1-hour (3600) state snapshots, written once per second."""

    def __init__(self, store_path: Path, max_entries: int = 3600):
        self.store_path = store_path
        self.max_entries = max_entries
        self._snapshots: List[Dict[str, Any]] = []
        self._load()

    def _load(self):
        """Load existing snapshots on startup."""
        if self.store_path.exists():
            try:
                with open(self.store_path) as f:
                    data = json.load(f)
                if isinstance(data, list):
                    self._snapshots = data[-self.max_entries :]
                elif isinstance(data, dict) and "snapshots" in data:
                    self._snapshots = data["snapshots"][-self.max_entries :]
            except Exception:
                self._snapshots = []

    def _save(self):
        """Persist snapshots to disk (atomic write)."""
        tmp = self.store_path.with_suffix(".tmp")
        with open(tmp, "w") as f:
            json.dump(self._snapshots, f)
        tmp.replace(self.store_path)

    def append(self, snapshot: Dict[str, Any]):
        """Add a snapshot, enforce rolling window."""
        snap = {"ts": time.time(), "iso": datetime.now().isoformat(), **snapshot}
        self._snapshots.append(snap)
        if len(self._snapshots) > self.max_entries:
            self._snapshots = self._snapshots[-self.max_entries :]
        self._save()

    def get_all(self) -> List[Dict[str, Any]]:
        """Return all snapshots (newest last)."""
        return self._snapshots

    def get_latest(self) -> Optional[Dict[str, Any]]:
        """Return most recent snapshot or None."""
        return self._snapshots[-1] if self._snapshots else None

    def get_since(self, since_ts: float) -> List[Dict[str, Any]]:
        """Return snapshots newer than given timestamp."""
        return [s for s in self._snapshots if s["ts"] >= since_ts]


async def state_persist_loop(store: StateStore, get_state_fn, interval: float = 1.0):
    """Background task: call get_state_fn() every `interval` seconds and store."""
    while True:
        try:
            snapshot = await get_state_fn()
            store.append(snapshot)
        except Exception as e:
            print(f"[state_store] persist error: {e}")
        await asyncio.sleep(interval)