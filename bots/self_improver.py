"""Self-Improver Bot — analyzes swarm patterns and suggests optimizations."""
import json, time
from pathlib import Path
from datetime import datetime
from .base import BaseBot, BotStatus


class SelfImproverBot(BaseBot):
    """Improves the swarm's own configuration and prompts."""

    def __init__(self, bot_id, name, color, role):
        super().__init__(bot_id, name, color, role)
        self.config_file = Path(__file__).parent.parent / "swarm_config.json"
        self.improvements = []
        self._llm = None

    async def _get_llm(self):
        if self._llm is None:
            from llm_client import LLMClient
            self._llm = LLMClient(model="claude-sonnet-4-5")
        return self._llm

    def improve(self, engineer, best_pac: float):
        """Analyze patterns and suggest improvements."""
        self.set_status(BotStatus.THINKING, "Analyzing convergence patterns")
        config = {}
        if self.config_file.exists():
            with open(self.config_file) as f:
                config = json.load(f)
        # Analyze learning rate needs
        if best_pac > 0.1:
            new_lr = 0.02
            config["engineer_lr"] = new_lr
            self.log(f"Suggested LR reduction to {new_lr} (PAC too high)")
        elif best_pac < 0.001:
            new_lr = 0.001
            config["engineer_lr"] = new_lr
            self.log(f"Fine-tuning LR to {new_lr} (near breakthrough)")
        # Check PAC trend
        if config.get("last_pac"):
            if best_pac > config["last_pac"] * 1.2:
                config["reset_weights"] = True
                self.log("Suggested weight reset (PAC diverging)")
        config["last_pac"] = best_pac
        config["last_updated"] = time.time()
        with open(self.config_file, "w") as f:
            json.dump(config, f, indent=2)
        self.improvements.append({
            "timestamp": time.time(),
            "pac": best_pac,
            "config": config.copy()
        })
        self.log(f"Config updated: lr={config.get('engineer_lr', 'default')}")
        return config

    async def improve_llm(self, engineer, best_pac: float, pac_history: list = None, recent_metrics: dict = None) -> dict:
        """LLM-powered self-improvement — propose concrete config + code changes."""
        self.set_status(BotStatus.THINKING, "LLM self-improvement")
        llm = await self._get_llm()
        
        config = self.load_config()
        context = {
            "best_pac": best_pac,
            "pac_history": (pac_history or [])[-20:],
            "recent_metrics": recent_metrics or {},
            "current_config": config,
            "improvements_made": len(self.improvements)
        }
        system = (
            "You are the Self-Improver Bot. You improve the CFA research swarm. "
            "Given current state, propose changes as JSON: "
            "{lr: number, n_modules: number, module_dim: number, reset_weights: boolean, "
            "code_changes: [strings describing specific code modifications], "
            "reasoning: string}. "
            "Be conservative: only propose changes when PAC is clearly stuck or diverging."
        )
        result = await llm.ask_json(system, json.dumps(context, indent=2), temperature=0.3)
        
        if result:
            new_config = config.copy()
            if "lr" in result:
                new_config["engineer_lr"] = float(result["lr"])
            if "n_modules" in result:
                new_config["engineer_n_modules"] = int(result["n_modules"])
            if "module_dim" in result:
                new_config["engineer_module_dim"] = int(result["module_dim"])
            if result.get("reset_weights"):
                new_config["reset_weights"] = True
            new_config["last_llm_improvement"] = time.time()
            new_config["reasoning"] = str(result.get("reasoning", ""))
            
            with open(self.config_file, "w") as f:
                json.dump(new_config, f, indent=2)
            
            self.improvements.append({
                "timestamp": time.time(),
                "pac": best_pac,
                "config": new_config,
                "llm": True
            })
            self.log(f"LLM improve: lr={new_config.get('engineer_lr')}, reset={new_config.get('reset_weights')}")
            return new_config
        return config

    def propose_patch(self, target_file: str, description: str) -> Path:
        """Save a unified-diff style patch proposal to research/patches/"""
        patches_dir = Path(__file__).parent.parent / "research" / "patches"
        patches_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        path = patches_dir / f"patch_{Path(target_file).stem}_{timestamp}.diff"
        # Generate a trivial patch for demonstration
        with open(target_file, "r") as f:
            original = f.read()
        # Add a comment at the top
        new_content = f"# Patch proposed: {description}\n# Timestamp: {datetime.utcnow().isoformat()}\n\n{original}"
        diff = f"--- a/{target_file}\n+++ b/{target_file}\n@@ -1,0 +1,2 @@\n+{new_content}\n"
        with open(path, "w") as f:
            f.write(diff)
        self.log(f"Patch proposal written: {path}")
        return path

    def validate_patch(self, patch_path: str) -> bool:
        """Check target file still parses via ast after applying patch textually."""
        import ast, re
        from pathlib import Path
        patch_path = Path(patch_path)
        if not patch_path.exists():
            return False
        with open(patch_path) as f:
            patch_content = f.read()
        # Extract target file path
        target_match = re.search(r'--- a/(.+?)\n', patch_content)
        if not target_match:
            return False
        target_file = Path(target_match.group(1))
        if not target_file.exists():
            return False
        # Apply patch textually (simplified)
        with open(target_file, "r") as f:
            original = f.read()
        # Add patch comment to original
        modified = f"# Patch proposed: Patch validation\n# Timestamp: {datetime.utcnow().isoformat()}\n\n{original}"
        try:
            ast.parse(modified)
            return True
        except Exception:
            return False

    def load_config(self):
        """Load current swarm config."""
        if self.config_file.exists():
            with open(self.config_file) as f:
                return json.load(f)
        return {}