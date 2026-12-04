"""Architect Bot — plans and coordinates experiments."""
from .base import BaseBot, BotStatus
import json
from pathlib import Path
from datetime import datetime
import time


class ArchitectBot(BaseBot):
    """Plans what to run next based on current state and history."""

    def __init__(self, bot_id, name, color, role):
        super().__init__(bot_id, name, color, role)
        self.history = []
        self.current_plan = None

    def plan_experiment(self, best_pac: float, cycles: int, metrics: dict) -> dict:
        """Decide the next experiment parameters."""
        self.set_status(BotStatus.THINKING, "Planning next experiment")

        if best_pac > 0.5:
            plan = {"lr": 0.05, "episodes": 10, "note": "High PAC — aggressive learning rate"}
        elif best_pac > 0.1:
            plan = {"lr": 0.02, "episodes": 5, "note": "Medium PAC — moderate learning rate"}
        elif best_pac > 0.01:
            plan = {"lr": 0.005, "episodes": 3, "note": "Close to breakthrough — fine-tuning"}
        else:
            plan = {"lr": 0.001, "episodes": 2, "note": "At breakthrough — validation"}

        plan["cycle"] = cycles
        self.current_plan = plan
        self.history.append(plan)
        self.log(f"Plan: lr={plan['lr']}, eps={plan['episodes']}, note={plan['note']}")
        return plan

    def generate_sweep(self, name: str, param_grid: dict) -> Path:
        """Generate CFA config sweep files in research/configs/NAME_*.json."""
        base_config = {
            "n_modules": 3,
            "module_dim": 64,
            "lr": 0.01,
            "seed": int(time.time()),
            "epochs": 100,
            "timestamp": datetime.utcnow().isoformat()
        }
        configs = []
        if "n_modules" in param_grid:
            for n in param_grid["n_modules"]:
                cfg = base_config.copy()
                cfg["n_modules"] = n
                configs.append(cfg)
        if "module_dim" in param_grid:
            for d in param_grid["module_dim"]:
                cfg = base_config.copy()
                cfg["module_dim"] = d
                configs.append(cfg)
        if "lr" in param_grid:
            for lr in param_grid["lr"]:
                cfg = base_config.copy()
                cfg["lr"] = lr
                configs.append(cfg)
        if "seed" in param_grid:
            for seed in param_grid["seed"]:
                cfg = base_config.copy()
                cfg["seed"] = seed
                configs.append(cfg)
        for i, cfg in enumerate(configs):
            path = Path(__file__).parent.parent / "research" / "configs" / f"{name}_config_{i}.json"
            with open(path, "w") as f:
                json.dump(cfg, f, indent=2)
        return Path(__file__).parent.parent / "research" / "configs" / f"{name}_config_0.json"

    def list_sweeps(self) -> list:
        """List all sweep config files in research/configs/"""
        configs_dir = Path(__file__).parent.parent / "research" / "configs"
        configs_dir.mkdir(parents=True, exist_ok=True)
        files = [f.name for f in configs_dir.glob("*.json") if f.is_file()]
        return sorted(files)

    def get_current_plan(self):
        return self.current_plan