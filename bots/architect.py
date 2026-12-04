"""Architect Bot — plans and coordinates experiments."""
from .base import BaseBot, BotStatus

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
    
    def get_current_plan(self):
        return self.current_plan
