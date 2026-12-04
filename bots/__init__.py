"""SwarmDesk bots package."""
from .base import BaseBot, BotStatus, ZONES, STATUS_TO_ZONE
from .architect import ArchitectBot
from .engineer import EngineerBot
from .analyst import AnalystBot
from .researcher import ResearcherBot
from .maintenance import MaintenanceBot
from .self_improver import SelfImproverBot

__all__ = [
    "BaseBot", "BotStatus", "ZONES", "STATUS_TO_ZONE",
    "ArchitectBot", "EngineerBot", "AnalystBot",
    "ResearcherBot", "MaintenanceBot", "SelfImproverBot"
]
