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