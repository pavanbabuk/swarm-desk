"""Maintenance Bot — cleans up old runs, monitors disk space."""
import tarfile, shutil, os
from pathlib import Path
from datetime import datetime, timedelta
from .base import BaseBot, BotStatus

class MaintenanceBot(BaseBot):
    """Archives old runs and monitors disk space."""
    
    def __init__(self, bot_id, name, color, role):
        super().__init__(bot_id, name, color, role)
        self.runs_root = Path("/Users/pavankottu/conserved_field_agent/.runs")
        self._llm = None
    
    async def _get_llm(self):
        if self._llm is None:
            from llm_client import LLMClient
            self._llm = LLMClient(model="claude-haiku-4-5")
        return self._llm
    
    def cleanup(self, max_age_days: int = 3):
        """Archive runs older than max_age_days."""
        self.set_status(BotStatus.CODE, "Archiving old runs")
        
        if not self.runs_root.exists():
            self.log("No .runs directory found")
            return 0
        
        archived = 0
        for run_dir in self.runs_root.iterdir():
            if not run_dir.is_dir() or run_dir.name == "archive":
                continue
            
            mtime = datetime.fromtimestamp(run_dir.stat().st_mtime)
            age = datetime.now() - mtime
            if age.total_seconds() > max_age_days * 86400:
                archive_dir = self.runs_root / "archive"
                archive_dir.mkdir(exist_ok=True)
                archive_file = archive_dir / f"{run_dir.name}.tar.gz"
                
                try:
                    with tarfile.open(archive_file, "w:gz") as tar:
                        tar.add(run_dir, arcname=run_dir.name)
                    shutil.rmtree(run_dir)
                    archived += 1
                    self.log(f"Archived {run_dir.name} -> {archive_file.name}")
                except Exception as e:
                    self.log(f"Failed to archive {run_dir.name}: {str(e)[:40]}")
        
        # Clean up pycache
        for pycache in self.runs_root.rglob("__pycache__"):
            shutil.rmtree(pycache, ignore_errors=True)
        
        if archived > 0:
            self.log(f"Cleanup complete: {archived} runs archived")
        else:
            self.log("No runs to archive")
        
        return archived
    
    def check_disk(self) -> dict:
        """Check available disk space."""
        import shutil as sh
        total, used, free = sh.disk_usage("/Users/pavankottu")
        self.log(f"Disk: {free//1024//1024}GB free of {total//1024//1024}GB")
        return {
            "total_gb": total // 1024**3,
            "used_gb": used // 1024**3,
            "free_gb": free // 1024**3,
            "low_space": free < 5 * 1024**3
        }

    async def health_check_llm(self, disk: dict = None) -> str:
        """LLM-powered maintenance report — summarize health and suggest actions."""
        self.set_status(BotStatus.THINKING, "LLM health check")
        llm = await self._get_llm()
        
        if disk is None:
            disk = self.check_disk()
        
        runs_list = []
        if self.runs_root.exists():
            for d in self.runs_root.iterdir():
                if d.is_dir() and d.name != "archive":
                    mtime = datetime.fromtimestamp(d.stat().st_mtime)
                    runs_list.append({"name": d.name, "age_days": (datetime.now() - mtime).days})
        
        context = {"disk": disk, "runs": runs_list[:10]}
        system = "You are the Maintenance Bot. Given disk and run data, report health as JSON: {status: 'ok'|'warning'|'critical', issues: [strings], actions: [strings]}."
        result = await llm.ask(system, json.dumps(context, indent=2), temperature=0.2, max_tokens=512)
        
        if result:
            self.log(f"LLM health: {result[:100]}...")
        return result
