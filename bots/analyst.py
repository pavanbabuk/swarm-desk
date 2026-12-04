"""Analyst Bot — processes results and detects breakthroughs."""
import json, time
from pathlib import Path
import numpy as np
from .base import BaseBot, BotStatus

class AnalystBot(BaseBot):
    """Analyzes experiment results and detects PAC convergence."""
    
    def __init__(self, bot_id, name, color, role):
        super().__init__(bot_id, name, color, role)
        self.pac_trend = []
        self.breakthrough_detected = False
        self.baseline_pac = None
    
    def analyze(self, metrics: dict, cycle: int) -> dict:
        """Analyze metrics from a run cycle."""
        self.set_status(BotStatus.READING, f"Analyzing cycle {cycle}")
        
        current_pac = metrics.get("mean_pac", 0)
        self.pac_trend.append({"cycle": cycle, "pac": current_pac, "timestamp": time.time()})
        if len(self.pac_trend) > 100:
            self.pac_trend = self.pac_trend[-100:]
        
        # Detect breakthrough
        if not self.breakthrough_detected and current_pac <= 0.001:
            self.breakthrough_detected = True
            self.log(f"🏆 BREAKTHROUGH at cycle {cycle}: PAC={current_pac:.6f}")
            self.save_breakthrough(cycle, current_pac)
        
        # Trend analysis
        trend = "stable"
        if len(self.pac_trend) >= 10:
            last_10 = [p["pac"] for p in self.pac_trend[-10:]]
            if last_10[-1] < last_10[0]:
                trend = "improving"
            elif last_10[-1] > last_10[0] * 1.5:
                trend = "diverging"
        
        result = {
            "cycle": cycle,
            "current_pac": current_pac,
            "best_pac": min(p["pac"] for p in self.pac_trend) if self.pac_trend else 0,
            "trend": trend,
            "breakthrough": self.breakthrough_detected
        }
        
        self.log(f"PAC={current_pac:.6f}, trend={trend}, breakthrough={self.breakthrough_detected}")
        self.set_status(BotStatus.SEARCHING, f"Checking trend: {trend}")
        return result
    
    def save_breakthrough(self, cycle, pac):
        """Save breakthrough result to the paper directory."""
        results_dir = Path("/Users/pavankottu/conserved_field_agent/paper")
        results_dir.mkdir(exist_ok=True)
        breakthrough = {
            "cycle": cycle,
            "pac": pac,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "note": "Achieved via continuous SwarmDesk research"
        }
        with open(results_dir / "breakthroughs.json", "w") as f:
            json.dump(breakthrough, f, indent=2)
        self.log(f"Breakthrough saved to paper/breakthroughs.json")
