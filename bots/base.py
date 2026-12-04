"""Base bot class for all SwarmDesk agents."""
import enum, time, json, logging
from datetime import datetime
from typing import Optional, List, Dict, Any
from pathlib import Path

LOG_DIR = Path(__file__).parent.parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

class BotStatus(enum.Enum):
    IDLE = "idle"
    CODE = "coding"
    EXECUTING = "executing"
    THINKING = "thinking"
    READING = "reading"
    SEARCHING = "searching"
    COLLABORATING = "collaborating"
    NEEDS_APPROVAL = "needs_approval"
    ERROR = "error"

# Zone coordinates for the virtual office (360x240 canvas)
ZONES = {
    "coding":     {"x": 30,  "y": 30},
    "research":   {"x": 260, "y": 30},
    "sync":       {"x": 155, "y": 100},
    "coffee":     {"x": 30,  "y": 170},
    "alert":      {"x": 260, "y": 170}
}

STATUS_TO_ZONE = {
    BotStatus.CODE: "coding",
    BotStatus.EXECUTING: "coding",
    BotStatus.SEARCHING: "research",
    BotStatus.READING: "research",
    BotStatus.COLLABORATING: "sync",
    BotStatus.THINKING: "sync",
    BotStatus.IDLE: "coffee",
    BotStatus.NEEDS_APPROVAL: "alert",
    BotStatus.ERROR: "alert"
}

class BaseBot:
    """Base class for all swarm bots."""
    
    def __init__(self, bot_id: str, name: str, color: str, role: str):
        self.bot_id = bot_id
        self.name = name
        self.color = color
        self.role = role
        self.status: BotStatus = BotStatus.IDLE
        self.task_text: str = "Starting up"
        self.x: float = ZONES["coffee"]["x"]
        self.y: float = ZONES["coffee"]["y"]
        self.target_x: float = self.x
        self.target_y: float = self.y
        self.log_lines: List[str] = []
        self._log_file = LOG_DIR / f"{bot_id}.log"
        
        # Initialize log file
        self.log(f"Bot {name} ({bot_id}) initialized")
        
    def log(self, msg: str):
        """Add a log line and persist it."""
        ts = datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}] {msg}"
        self.log_lines.append(line)
        if len(self.log_lines) > 200:
            self.log_lines = self.log_lines[-200:]
        # Persist to file
        with open(self._log_file, "a") as f:
            f.write(line + "\n")
    
    def set_status(self, status: BotStatus, task_text: Optional[str] = None):
        """Update bot status and task text."""
        self.status = status
        if task_text:
            self.task_text = task_text
        self.log(f"{status.value}: {self.task_text}")
        
        # Update target position
        zone_key = STATUS_TO_ZONE.get(status, "coffee")
        zone = ZONES[zone_key]
        import random
        self.target_x = zone["x"] + random.uniform(-10, 10)
        self.target_y = zone["y"] + random.uniform(-10, 10)
        
    def update_position(self):
        """Smooth lerp movement toward target."""
        self.x += (self.target_x - self.x) * 0.15
        self.y += (self.target_y - self.y) * 0.15
    
    def to_dict(self) -> Dict[str, Any]:
        """Serialize bot for WebSocket/JSON."""
        return {
            "id": self.bot_id,
            "name": self.name,
            "color": self.color,
            "role": self.role,
            "status": self.status.value,
            "taskText": self.task_text,
            "x": round(self.x, 1),
            "y": round(self.y, 1),
            "targetX": round(self.target_x, 1),
            "targetY": round(self.target_y, 1),
            "logLines": self.log_lines[-20:]
        }
