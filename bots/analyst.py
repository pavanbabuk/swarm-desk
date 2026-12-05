"""Analyst Bot — processes results and detects breakthroughs."""
import json, time
from pathlib import Path
import numpy as np
from datetime import datetime
from .base import BaseBot, BotStatus


class AnalystBot(BaseBot):
    """Analyzes experiment results and detects PAC convergence."""

    def __init__(self, bot_id, name, color, role):
        super().__init__(bot_id, name, color, role)
        self.pac_trend = []
        self.breakthrough_detected = False
        self.baseline_pac = None
        self._llm = None

    async def _get_llm(self):
        if self._llm is None:
            from llm_client import LLMClient
            self._llm = LLMClient(model="claude-sonnet-4-5")
        return self._llm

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

    async def analyze_llm(self, metrics: dict, cycle: int, recent_pacs: list = None) -> dict:
        """LLM-powered analysis — interpret trends, suggest next steps."""
        self.set_status(BotStatus.THINKING, "LLM analyzing results")
        llm = await self._get_llm()
        
        context = {
            "cycle": cycle,
            "metrics": metrics,
            "recent_pacs": (recent_pacs or self.pac_trend[-20:])[-20:],
            "breakthrough": self.breakthrough_detected
        }
        system = (
            "You are the Analyst Bot. Analyze CFA experiment results. "
            "Respond as JSON: {trend: 'improving'|'stable'|'diverging'|'stalled', "
            "diagnosis: string, suggestion: string, priority: 'high'|'medium'|'low', "
            "should_reset_weights: boolean, suggested_lr: number or null}. "
            "Be specific in your diagnosis — what's causing the trend?"
        )
        result = await llm.ask_json(system, json.dumps(context, indent=2), temperature=0.3)
        
        if result:
            self.log(f"LLM: trend={result.get('trend')}, diag={str(result.get('diagnosis', ''))[:60]}")
            return result
        return {}

    def analyze_pac_series(self, values: list) -> dict:
        """Analyze PAC series: trend slope, p-value, convergence, best, mean."""
        n = len(values)
        if n < 2:
            return {
                "trend_slope": 0.0,
                "trend_p_value": 1.0,
                "converged": False,
                "best": max(values) if values else 0.0,
                "mean": np.mean(values) if values else 0.0
            }
        mean = np.mean(values)
        std = np.std(values, ddof=1)
        # t-statistic = mean / (std / sqrt(n))
        if std == 0:
            t_stat = 0.0
            p_value = 1.0
        else:
            t_stat = mean / (std / np.sqrt(n))
            # Two-tailed t-test p-value using normal approximation
            from math import sqrt
            def norm_cdf(x):
                return 0.5 * (1 + (1 / (1 + 0.2316419 * abs(x)) ** 12) ** 12 * (
                    1.000000000190015 * sqrt(abs(x)) - 1.149851149388486 * abs(x) + 1.592373550155308 * abs(x) ** 2 -
                    0.839413086455639 * abs(x) ** 3 - 1.283577518672690 * abs(x) ** 4 + 0.914624893222445 * abs(x) ** 5))
            p_value = 2 * (1 - norm_cdf(abs(t_stat)))
        # Linear regression slope
        x = np.arange(n)
        slope = np.polyfit(x, values, 1)[0]
        trend_slope = slope
        # Converged if last 20% of values are within 0.01 of min
        converged = False
        if n >= 5:
            threshold = 0.01
            tail_len = max(1, n // 5)
            tail_vals = values[-tail_len:]
            min_val = min(tail_vals)
            converged = all(abs(v - min_val) < threshold for v in tail_vals)
        return {
            "trend_slope": float(trend_slope),
            "trend_p_value": float(p_value),
            "converged": bool(converged),
            "best": float(max(values)) if values else 0.0,
            "mean": float(mean)
        }

    def export_convergence_data(self, cycles: list, pacs: list, best_cycle: int = None) -> Path:
        """Export convergence data to research/convergence.json"""
        data = {
            "cycles": cycles,
            "pacs": pacs,
            "best_cycle": best_cycle if best_cycle is not None else None,
            "timestamp": datetime.utcnow().isoformat()
        }
        path = Path(__file__).parent.parent / "research" / "convergence.json"
        with open(path, "w") as f:
            json.dump(data, f, indent=2)
        return path

    def save_breakthrough(self, cycle, pac):
        """Save breakthrough result to the paper directory."""
        results_dir = Path(__file__).parent.parent / "research"
        results_dir.mkdir(exist_ok=True)
        breakthrough = {
            "cycle": cycle,
            "pac": pac,
            "timestamp": datetime.utcnow().isoformat(),
            "note": "Achieved via continuous SwarmDesk research"
        }
        with open(results_dir / "breakthroughs.json", "w") as f:
            json.dump(breakthrough, f, indent=2)
        self.log(f"Breakthrough saved to research/breakthroughs.json")