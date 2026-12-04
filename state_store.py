"""State Store — JSON snapshot persistence for SwarmDesk office state."""
import json
import time
import os
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any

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
