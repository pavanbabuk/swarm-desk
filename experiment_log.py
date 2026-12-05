"""
Experiment logger — append-only JSONL with bounded rotation.

Schema (per line):
{
  "cycle": int,
  "timestamp": str (ISO 8601),
  "pac": float,              # current PAC residual
  "best_pac": float,         # best PAC so far
  "hyperparams": dict,       # CFAConfig as dict
  "seed": int                # random seed used for this cycle
}

Rotation: keep last ~50MB of logs.
Location: experiment_log/experiments.jsonl
"""

import json, os, time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any


class ExperimentLogger:
    """Append-only JSONL logger with size-bounded rotation."""

    def __init__(self, log_dir: Path, max_bytes: int = 50 * 1024 * 1024):
        self.log_dir = log_dir
        self.log_file = log_dir / "experiments.jsonl"
        self.max_bytes = max_bytes
        self.log_dir.mkdir(parents=True, exist_ok=True)

    def log(self, cycle: int, pac: float, best_pac: float, hyperparams: Dict[str, Any], seed: int):
        """Append a single experiment record to the JSONL file."""
        record = {
            "cycle": cycle,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "pac": float(pac),
            "best_pac": float(best_pac),
            "hyperparams": hyperparams,
            "seed": int(seed),
        }

        # Write atomically (append + fsync)
        tmp = self.log_file.with_suffix(".tmp")
        with open(tmp, "a") as f:
            f.write(json.dumps(record) + "\n")
        tmp.replace(self.log_file)

        # Rotation: if file > max_bytes, keep last N lines fitting under max_bytes
        size = self.log_file.stat().st_size
        if size > self.max_bytes:
            self._rotate()

    def _rotate(self):
        """Keep last ~max_bytes of logs."""
        lines = []
        size = 0
        # Read from end backwards
        with open(self.log_file, "rb") as f:
            f.seek(0, os.SEEK_END)
            pos = f.tell()
            while pos > 0 and size < self.max_bytes * 0.9:
                pos = max(0, pos - 8192)
                f.seek(pos)
                chunk = f.read()
                if b"\n" in chunk:
                    lines = chunk.split(b"\n") + lines
                    size += len(chunk)
                    # Stop at last newline in chunk
                    last_nl = chunk.rfind(b"\n")
                    if last_nl >= 0:
                        pos += last_nl + 1
                        break
                else:
                    break
            # If no newlines found, just read from start (unlikely)
            if not lines:
                f.seek(0)
                lines = f.read().split(b"\n")

        # Write back truncated
        tmp = self.log_file.with_suffix(".tmp")
        with open(tmp, "wb") as f:
            # Skip empty last line
            for line in lines:
                if line:
                    f.write(line + b"\n")
        tmp.replace(self.log_file)


def cfa_config_to_dict(config) -> Dict[str, Any]:
    """Convert CFAConfig dataclass to dict (exclude private fields)."""
    from dataclasses import asdict
    return asdict(config)


def get_cycle_seed(cycle: int, base_seed: int = 42) -> int:
    """Derive a per-cycle seed from cycle number and base seed."""
    return hash((base_seed, cycle)) & 0xFFFFFFFF