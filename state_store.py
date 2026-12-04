"""State store — per-second JSON snapshots with 1-hour rolling window."""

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


# --- Function-based API (PR #6) ---

SNAPSHOT_DIR = Path(__file__).parent / "state_store" / "snapshots"
SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)

SNAPSHOT_INTERVAL = 5  # seconds
CLEANUP_MAX_AGE = 3600  # 1 hour in seconds


def _snapshot_path() -> Path:
    """Generate snapshot filename with timestamp."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return SNAPSHOT_DIR / f"state_{ts}.json"


def save_snapshot(office_state: Dict[str, Any]) -> Path:
    """Save office state as JSON snapshot."""
    path = _snapshot_path()
    with open(path, "w") as f:
        json.dump(office_state, f, indent=2)
    _cleanup_old_snapshots()
    return path


def _cleanup_old_snapshots() -> None:
    """Remove snapshots older than CLEANUP_MAX_AGE."""
    now = time.time()
    for f in SNAPSHOT_DIR.glob("state_*.json"):
        try:
            mtime = f.stat().st_mtime
            if now - mtime > CLEANUP_MAX_AGE:
                f.unlink()
        except Exception:
            pass


def load_latest() -> Optional[Dict[str, Any]]:
    """Load the most recent snapshot, if any."""
    snapshots = sorted(SNAPSHOT_DIR.glob("state_*.json"), reverse=True)
    if not snapshots:
        return None
    try:
        with open(snapshots[0]) as f:
            return json.load(f)
    except Exception:
        return None


def list_snapshots() -> list[Path]:
    """Return all snapshot files, newest first."""
    return sorted(SNAPSHOT_DIR.glob("state_*.json"), reverse=True)


def clear_snapshots() -> int:
    """Remove all snapshots. Returns count removed."""
    count = 0
    for f in SNAPSHOT_DIR.glob("state_*.json"):
        try:
            f.unlink()
            count += 1
        except Exception:
            pass
    return count
