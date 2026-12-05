"""
State store — per-second JSON snapshots with 1-hour rolling window.
"""

import asyncio, inspect, json, time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


class StateStore:
    """Rolling 1-hour (3600) state snapshots, written once per second."""

    def __init__(self, store_path: Path, max_entries: int = 3600):
        if max_entries < 1:
            raise ValueError("max_entries must be positive")
        self.store_path = store_path
        self.max_entries = max_entries
        self._snapshots: List[Dict[str, Any]] = []
        self._load()

    def _load(self):
        """Load existing snapshots on startup."""
        if self.store_path.exists():
            try:
                with open(self.store_path, encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    snapshots = data
                elif isinstance(data, dict) and "snapshots" in data:
                    snapshots = data["snapshots"]
                else:
                    snapshots = []
                self._snapshots = [
                    snapshot for snapshot in snapshots
                    if isinstance(snapshot, dict) and isinstance(snapshot.get("ts"), (int, float))
                ][-self.max_entries :]
            except Exception:
                self._snapshots = []

    def _save(self):
        """Persist snapshots to disk (atomic write)."""
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.store_path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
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
        return list(self._snapshots)

    def get_latest(self) -> Optional[Dict[str, Any]]:
        """Return most recent snapshot or None."""
        return self._snapshots[-1] if self._snapshots else None

    def get_since(self, since_ts: float) -> List[Dict[str, Any]]:
        """Return snapshots newer than given timestamp."""
        return [s for s in self._snapshots if s.get("ts", 0) >= since_ts]

    # --- Config persistence for best PAC + hyperparams ---

    def config_best_path(self) -> Path:
        """Path to best config JSON (sibling to state store)."""
        return self.store_path.parent / "config_best.json"

    def save_config(self, best_pac: float, config_dict: dict):
        """Persist best PAC + hyperparams config to config_best.json."""
        data = {
            "best_pac": best_pac,
            "config": config_dict,
            "saved_at": datetime.utcnow().isoformat() + "Z",
        }
        tmp = self.config_best_path().with_suffix(".tmp")
        with open(tmp, "w") as f:
            json.dump(data, f, indent=2)
        tmp.replace(self.config_best_path())

    def load_config(self) -> Optional[tuple[float, dict]]:
        """Load best PAC + config from config_best.json. Returns (best_pac, config) or None."""
        path = self.config_best_path()
        if not path.exists():
            return None
        try:
            with open(path) as f:
                data = json.load(f)
            best_pac = float(data.get("best_pac", float("inf")))
            config = data.get("config", {})
            return best_pac, config
        except Exception:
            return None


async def state_persist_loop(store: StateStore, get_state_fn, interval: float = 1.0):
    """Background task: call get_state_fn() every `interval` seconds and store."""
    while True:
        try:
            snapshot = get_state_fn()
            if inspect.isawaitable(snapshot):
                snapshot = await snapshot
            store.append(snapshot)
        except Exception as e:
            print(f"[state_store] persist error: {e}")
        await asyncio.sleep(interval)
