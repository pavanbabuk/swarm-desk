"""Self-Improver Bot — analyzes swarm patterns and suggests optimizations."""
import json, time
from pathlib import Path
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
    
    def load_config(self):
        """Load current swarm config."""
        if self.config_file.exists():
            with open(self.config_file) as f:
                return json.load(f)
        return {}
