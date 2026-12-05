"""Research pipeline orchestration for Phase 2 automation."""
import json
import time
import pathlib
from datetime import datetime
from pathlib import Path


class ResearchPipeline:
    """Orchestrates daily research, sweep generation, analysis, and patch proposals."""

    def __init__(self, research_dir: Path = Path("research")):
        self.research_dir = research_dir
        self.findings_file = research_dir / "findings.jsonl"
        self.proposals_dir = research_dir / "proposals"
        self.configs_dir = research_dir / "configs"
        self.convergence_file = research_dir / "convergence.json"
        self.patches_dir = research_dir / "patches"

        # Create directories
        self.proposals_dir.mkdir(parents=True, exist_ok=True)
        self.configs_dir.mkdir(parents=True, exist_ok=True)
        self.patches_dir.mkdir(parents=True, exist_ok=True)

    def append_finding(self, finding: dict):
        """Append a research finding to findings.jsonl."""
        finding["timestamp"] = datetime.utcnow().isoformat()
        with open(self.findings_file, "a") as f:
            f.write(json.dumps(finding) + "\n")

    def write_proposal(self, query: str, proposal: dict) -> Path:
        """Write an experiment proposal to research/proposals/"""
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        path = self.proposals_dir / f"proposal_{query.replace(' ', '_')}_{timestamp}.json"
        with open(path, "w") as f:
            json.dump(proposal, f, indent=2)
        return path

    def write_sweep_config(self, name: str, config: dict) -> Path:
        """Write a hyperparameter sweep config to research/configs/"""
        path = self.configs_dir / f"{name}.json"
        with open(path, "w") as f:
            json.dump(config, f, indent=2)
        return path

    def write_convergence(self, data: dict):
        """Write convergence data to research/convergence.json"""
        with open(self.convergence_file, "w") as f:
            json.dump(data, f, indent=2)

    def write_patch_proposal(self, target_file: str, description: str, diff: str) -> Path:
        """Save a patch proposal to research/patches/"""
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        path = self.patches_dir / f"patch_{Path(target_file).stem}_{timestamp}.diff"
        with open(path, "w") as f:
            f.write(f"# {description}\n")
            f.write(f"# Target: {target_file}\n")
            f.write(f"# Timestamp: {datetime.utcnow().isoformat()}\n")
            f.write("```diff\n")
            f.write(diff)
            f.write("\n```\n")
        return path