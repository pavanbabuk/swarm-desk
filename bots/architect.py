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
        self._llm = None

    async def _get_llm(self):
        if self._llm is None:
            from llm_client import LLMClient
            self._llm = LLMClient(model="claude-sonnet-4-5")
        return self._llm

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

    async def plan_experiment_llm(self, best_pac: float, cycles: int, metrics: dict, recent_trend: list = None) -> dict:
        """LLM-powered experiment planning — uses context to propose smarter configs."""
        self.set_status(BotStatus.THINKING, "LLM planning next experiment")
        llm = await self._get_llm()

        context = {
            "best_pac": best_pac,
            "cycle": cycles,
            "metrics": metrics,
            "recent_trend": recent_trend or [],
            "last_plans": self.history[-5:] if self.history else []
        }
        system = (
            "You are the Architect Bot of a CFA (Conserved Field Agent) research swarm. "
            "You plan experiments to minimize PAC (PAC residual = conservation violation). "
            "Propose the next experiment config as JSON: {lr, episodes, n_modules, module_dim, note}. "
            "lr is learning rate, episodes is how many CFA episodes to run. "
            "Be strategic: if PAC is high, increase lr and episodes. If plateauing, change architecture. "
            "If near breakthrough, fine-tune."
        )
        user = json.dumps(context, indent=2)
        result = await llm.ask_json(system, user, temperature=0.4)

        if not result:
            self.log("LLM plan failed — falling back to heuristic")
            return self.plan_experiment(best_pac, cycles, metrics)

        plan = {
            "lr": float(result.get("lr", 0.01)),
            "episodes": int(result.get("episodes", 5)),
            "n_modules": int(result.get("n_modules", 4)),
            "module_dim": int(result.get("module_dim", 64)),
            "note": str(result.get("note", "LLM plan")),
            "cycle": cycles,
            "llm_planned": True
        }
        self.current_plan = plan
        self.history.append(plan)
        self.log(f"LLM Plan: lr={plan['lr']}, eps={plan['episodes']}, note={plan['note'][:60]}")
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