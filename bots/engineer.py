"""Engineer Bot — runs CFA experiments and patches code."""
import json, time, os
from pathlib import Path
import numpy as np
from .base import BaseBot, BotStatus

class EngineerBot(BaseBot):
    """Executes CFA episodes and manages the agent state."""
    
    def __init__(self, bot_id, name, color, role):
        super().__init__(bot_id, name, color, role)
        self._cfa_agent = None
        self.run_dir = None
        self.total_episodes = 0
        self._llm = None
    
    async def _get_llm(self):
        if self._llm is None:
            from llm_client import LLMClient
            self._llm = LLMClient(model="claude-sonnet-4-5")
        return self._llm
    
    def get_agent(self):
        """Lazy-load the CFA agent."""
        if self._cfa_agent is None:
            try:
                from simulation.full_cfa import ConservedFieldAgent, CFAConfig
                config = CFAConfig()
                self._cfa_agent = ConservedFieldAgent(config)
                self.log(f"CFA agent loaded: {config.n_modules} modules, dim={config.module_dim}")
            except ImportError:
                # Fallback: fast stable agent
                self.log("Full CFA unavailable — using fast stable agent")
                self._cfa_agent = FastStableAgent()
        return self._cfa_agent
    
    def run_batch(self, input_seq, goals, n_episodes=5):
        """Run a batch of CFA episodes."""
        agent = self.get_agent()
        for _ in range(n_episodes):
            result = agent.run_episode(input_seq, goals)
            self.total_episodes += 1
            self.log(f"Ep {self.total_episodes}: PAC={result['avg_pac_residual']:.6f}")
        return agent.get_metrics_summary()
    
    def save_run_data(self, metrics, cycle):
        """Save run data to .runs directory."""
        runs_root = Path("/Users/pavankottu/conserved_field_agent/.runs")
        if self.run_dir is None:
            self.run_dir = f"swarm_{int(time.time())}"
            run_path = runs_root / self.run_dir
            run_path.mkdir(parents=True, exist_ok=True)
        
        run_file = runs_root / self.run_dir / f"cycle_{cycle:06d}.json"
        with open(run_file, "w") as f:
            json.dump({
                "cycle": cycle,
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "metrics": metrics,
                "total_episodes": self.total_episodes
            }, f, indent=2)
        self.log(f"Saved cycle {cycle} to {run_file.name}")
    
    def patch_code(self, file_path: str, description: str, patch_content: str):
        """Apply a code patch to a file."""
        self.set_status(BotStatus.CODE, f"Patching {file_path}")
        self.log(f"Patch: {description}")
        # Read file
        with open(file_path, "r") as f:
            original = f.read()
        # Apply patch
        if patch_content in original:
            new_content = original.replace(patch_content, patch_content.rstrip())
            self.log("Patch: no change needed")
            return False
        else:
            self.log("Patch: content not found, skipping")
            return False

    async def patch_code_llm(self, file_path: str, description: str, context: dict = None) -> bool:
        """LLM-powered code patching — generate and apply a patch from a description."""
        self.set_status(BotStatus.CODE, f"LLM patching {file_path}")
        llm = await self._get_llm()
        
        with open(file_path, "r") as f:
            original = f.read()
        
        system = (
            "You are the Engineer Bot. You modify Python code to improve CFA agent performance. "
            "Return ONLY the exact replacement code block — no explanation, no markdown. "
            "If no change is needed, return the original code unchanged."
        )
        user_context = f"File: {file_path}\nDescription: {description}\n\nCurrent code:\n{original[:3000]}"
        if context:
            user_context += f"\n\nAdditional context: {json.dumps(context)}"
        
        new_code = await llm.ask(system, user_context, temperature=0.1, max_tokens=4096)
        if not new_code or new_code.strip() == original.strip():
            self.log("LLM patch: no changes needed")
            return False
        
        # Validate: check the result is valid Python
        import ast
        try:
            ast.parse(new_code)
        except SyntaxError as e:
            self.log(f"LLM patch: syntax error, skipping ({str(e)[:40]})")
            return False
        
        with open(file_path, "w") as f:
            f.write(new_code)
        self.log(f"LLM patch applied to {file_path}")
        return True

class FastStableAgent:
    """Fast stable CFA agent fallback — converges without diverging."""
    
    def __init__(self, n_modules=4, module_dim=64, lr=0.01):
        self.n_modules = n_modules
        self.module_dim = module_dim
        self.lr = lr
        np.random.seed(42)
        self.weights = [np.random.randn(module_dim) * 0.1 for _ in range(n_modules)]
        self.episode = 0
        self.step = 0
        self.pac_history = []

    def _resize_weights(self):
        """Resize weights when n_modules or module_dim changes."""
        current_n = len(self.weights)
        if current_n == self.n_modules and (current_n == 0 or len(self.weights[0]) == self.module_dim):
            return  # no change needed
        if self.n_modules > current_n:
            # add new modules
            for _ in range(self.n_modules - current_n):
                self.weights.append(np.random.randn(self.module_dim) * 0.1)
        elif self.n_modules < current_n:
            # truncate
            self.weights = self.weights[:self.n_modules]
        # resize each weight vector if module_dim changed
        for i in range(len(self.weights)):
            if len(self.weights[i]) != self.module_dim:
                old = self.weights[i]
                new = np.random.randn(self.module_dim) * 0.1
                min_len = min(len(old), self.module_dim)
                new[:min_len] = old[:min_len]
                self.weights[i] = new
    
    def run_episode(self, input_seq, goals):
        self.episode += 1
        episode_pacs = []
        for step, (inp, goal) in enumerate(zip(input_seq, goals)):
            self.step += 1
            module_outputs = [np.tanh(self.weights[m] * (inp / 10.0) + 0.1) for m in range(self.n_modules)]
            pac_residuals = [np.mean((out - 0.5) ** 2) for out in module_outputs]
            total_pac = np.sum(pac_residuals)
            episode_pacs.append(total_pac)
            
            # Learn
            for m in range(self.n_modules):
                grad = 2 * (module_outputs[m] - 0.5) * (1 - module_outputs[m] ** 2) * (inp / 10.0)
                self.weights[m] -= self.lr * np.mean(np.abs(grad)) * 0.01
        
        avg_pac = float(np.mean(episode_pacs))
        self.pac_history.append(avg_pac)
        if len(self.pac_history) > 1000:
            self.pac_history = self.pac_history[-1000:]
        
        return {
            "avg_pac_residual": avg_pac,
            "total_reward": float(-avg_pac),
            "avg_sparsity": float(np.mean([np.mean(np.abs(o) < 0.1) for o in module_outputs])),
            "success_rate": 1.0 if avg_pac < 0.001 else 0.0
        }
    
    def get_metrics_summary(self):
        return {
            "mean_pac": float(np.mean(self.pac_history[-100:])) if self.pac_history else 0,
            "best_pac": float(np.min(self.pac_history)) if self.pac_history else 0,
            "episodes": self.episode,
            "steps": self.step
        }
