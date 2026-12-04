"""SwarmDesk — Autonomous CFA Research Swarm with Live Office UI"""
import asyncio
import json
import time
import logging
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any

# Try FastAPI + WebSocket
try:
    from fastapi import FastAPI, WebSocket
    from fastapi.responses import HTMLResponse, FileResponse
    from fastapi.staticfiles import StaticFiles
    import uvicorn
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False
    import http.server, socketserver
    print("FastAPI not found — using basic HTTP server. Install with: pip install fastapi uvicorn")

# Bot imports
sys.path.insert(0, str(Path(__file__).parent))
from bots.base import BaseBot, BotStatus
from bots.architect import ArchitectBot
from bots.engineer import EngineerBot
from bots.analyst import AnalystBot
from bots.researcher import ResearcherBot
from bots.maintenance import MaintenanceBot
from bots.self_improver import SelfImproverBot

# State store
from state_store import save_snapshot, load_latest

# Office path
OFFICE_PATH = Path(__file__).parent / "office.html"
LOG_DIR = Path(__file__).parent / "logs"
STATE_FILE = Path(__file__).parent / "state.json"
STATE_STORE_FILE = Path(__file__).parent / "state_snapshots.json"
LOG_DIR.mkdir(exist_ok=True)

# Global state
state = {
    "bots": {},
    "cycle": 0,
    "best_pac": float("inf"),
    "started_at": None,
    "status": "stopped"
}

# WebSocket connections
ws_connections: list = []

# Snapshot task handle
_snapshot_task: Optional[asyncio.Task] = None


async def broadcast_state():
    """Send current state to all connected WebSocket clients."""
    payload = json.dumps({
        "type": "state_update",
        "bots": {k: v.to_dict() for k, v in state["bots"].items()},
        "cycle": state["cycle"],
        "best_pac": state["best_pac"] if state["best_pac"] != float("inf") else None,
        "status": state["status"]
    })
    dead = []
    for ws in ws_connections:
        try:
            await ws.send_text(payload)
        except Exception:
            dead.append(ws)
    for d in dead:
        ws_connections.remove(d)


def save_state():
    """Persist state to JSON."""
    serializable = {
        "cycle": state["cycle"],
        "best_pac": state["best_pac"] if state["best_pac"] != float("inf") else None,
        "status": state["status"],
        "started_at": state["started_at"],
        "bots": {k: v.to_dict() for k, v in state["bots"].items()}
    }
    with open(STATE_FILE, "w") as f:
        json.dump(serializable, f, indent=2)


def load_state():
    """Load state from JSON."""
    global state
    if STATE_FILE.exists():
        with open(STATE_FILE) as f:
            data = json.load(f)
        state["cycle"] = data.get("cycle", 0)
        state["best_pac"] = data.get("best_pac", float("inf"))
        state["status"] = data.get("status", "stopped")
        state["started_at"] = data.get("started_at")


def _build_office_state() -> Dict[str, Any]:
    """Build serializable office state for snapshots/API."""
    return {
        "cycle": state["cycle"],
        "best_pac": state["best_pac"] if state["best_pac"] != float("inf") else None,
        "status": state["status"],
        "started_at": state["started_at"],
        "bots": {k: v.to_dict() for k, v in state["bots"].items()}
    }


async def _snapshot_loop():
    """Background task: save snapshot every 5 seconds."""
    while True:
        await asyncio.sleep(5)
        try:
            save_snapshot(_build_office_state())
        except Exception as e:
            print(f"Snapshot save failed: {e}")


# ---- Initialize bots ----
def init_bots():
    """Create all bot instances."""
    bots = {
        "architect": ArchitectBot("architect", "Architect", "#ff6b9d", "Coordinator"),
        "engineer": EngineerBot("engineer", "Engineer", "#4ecdc4", "CFA Runner"),
        "analyst": AnalystBot("analyst", "Analyst", "#ffe66d", "Data Scientist"),
        "researcher": ResearcherBot("researcher", "Researcher", "#c084fc", "Online Research"),
        "maintenance": MaintenanceBot("maintenance", "Maintenance", "#95e1d3", "Cleanup"),
        "self_improver": SelfImproverBot("self_improver", "Improver", "#f472b6", "Self-Optimization"),
    }
    state["bots"] = bots
    load_state()
    
    # Try to load latest snapshot from state_store
    snapshot = load_latest()
    if snapshot:
        state["cycle"] = snapshot.get("cycle", state["cycle"])
        state["best_pac"] = snapshot.get("best_pac", state["best_pac"])
        state["status"] = snapshot.get("status", state["status"])
        state["started_at"] = snapshot.get("started_at", state["started_at"])
        print(f"Loaded snapshot: cycle={state['cycle']}, best_pac={state['best_pac']}")
    
    print(f"Initialized {len(bots)} bots")
    for bid, bot in bots.items():
        bot.log(f"Bot {bot.name} ({bid}) initialized")
        bot.status = BotStatus.IDLE


# ---- Main swarm loop ----
async def swarm_loop():
    """Run the continuous swarm cycle."""
    global state
    state["status"] = "running"
    state["started_at"] = datetime.now().isoformat()
    print(f"🚀 Swarm started at {state['started_at']}")
    
    architect = state["bots"]["architect"]
    engineer = state["bots"]["engineer"]
    analyst = state["bots"]["analyst"]
    researcher = state["bots"]["researcher"]
    maintenance = state["bots"]["maintenance"]
    improver = state["bots"]["self_improver"]
    
    cfa_agent = engineer.get_agent()
    input_seq = list(range(10))
    goals = [i % 4 for i in input_seq]
    
    while state["status"] == "running":
        cycle_start = time.time()
        state["cycle"] += 1
        
        # ---- PHASE 1: ARCHITECT plans ----
        architect.status = BotStatus.THINKING
        architect.task_text = f"Cycle {state['cycle']}: Planning experiment"
        architect.log(f"Cycle {state['cycle']} starting")
        await broadcast_state()
        await asyncio.sleep(0.3)
        
        # Researcher occasionally
        if state["cycle"] % 20 == 1:
            researcher.status = BotStatus.SEARCHING
            researcher.task_text = "Searching arXiv for CFA papers"
            researcher.log("Starting online research")
            await broadcast_state()
            await asyncio.sleep(0.5)
            try:
                researcher.do_research()
                researcher.status = BotStatus.READING
                researcher.task_text = "Analyzing research findings"
            except Exception as e:
                researcher.status = BotStatus.ERROR
                researcher.task_text = f"Research failed: {str(e)[:30]}"
                researcher.log(f"Error: {e}")
            await broadcast_state()
            await asyncio.sleep(0.5)
            researcher.status = BotStatus.IDLE
            researcher.task_text = "Research complete"
        
        # Self-improver occasionally
        if state["cycle"] % 30 == 0:
            improver.status = BotStatus.THINKING
            improver.task_text = "Analyzing convergence patterns"
            improver.log(f"Evaluating improvement strategies (best PAC: {state['best_pac']:.4f})")
            try:
                improver.improve(engineer, state["best_pac"])
                improver.status = BotStatus.CODE
                improver.task_text = "Applying optimizations"
            except Exception as e:
                improver.log(f"Improve failed: {e}")
                improver.status = BotStatus.IDLE
            await broadcast_state()
            await asyncio.sleep(0.5)
            improver.status = BotStatus.IDLE
            improver.task_text = "Idle"
        
        # Maintenance occasionally
        if state["cycle"] % 10 == 0:
            maintenance.status = BotStatus.CODE
            maintenance.task_text = "Archiving old runs"
            try:
                maintenance.cleanup()
                maintenance.log("Cleanup complete")
            except Exception as e:
                maintenance.log(f"Cleanup error: {e}")
            await broadcast_state()
            await asyncio.sleep(0.3)
            maintenance.status = BotStatus.IDLE
            maintenance.task_text = "Monitoring"
        
        # ---- PHASE 2: ENGINEER runs CFA ----
        engineer.status = BotStatus.EXECUTING
        engineer.task_text = f"Running 5 CFA episodes"
        await broadcast_state()
        
        for ep in range(5):
            result = cfa_agent.run_episode(input_seq, goals)
            engineer.log(f"Ep {cfa_agent.episode}: PAC={result['avg_pac_residual']:.6f}, Reward={result['total_reward']:.4f}")
            if cfa_agent.episode % 10 == 0:
                await broadcast_state()
        
        engineer.status = BotStatus.CODE
        engineer.task_text = f"Logging {cfa_agent.episode} episodes"
        await broadcast_state()
        await asyncio.sleep(0.3)
        
        # ---- PHASE 3: ANALYST processes ----
        analyst.status = BotStatus.READING
        analyst.task_text = "Processing PAC metrics"
        await broadcast_state()
        await asyncio.sleep(0.5)
        
        metrics = cfa_agent.get_metrics_summary()
        current_pac = metrics.get("mean_pac", state["best_pac"])
        
        if current_pac < state["best_pac"]:
            state["best_pac"] = current_pac
            analyst.log(f"🎯 NEW BEST PAC: {current_pac:.6f}")
            if current_pac <= 0.001:
                analyst.log("🏆 BREAKTHROUGH! PAC <= 0.001 achieved!")
                for bot in state["bots"].values():
                    bot.status = BotStatus.COLLABORATING
                    bot.task_text = "🎉 BREAKTHROUGH!"
                await broadcast_state()
                await asyncio.sleep(3)
        else:
            analyst.log(f"PAC: {current_pac:.6f} (best: {state['best_pac']:.6f})")
        
        # Save run data
        if state["cycle"] % 5 == 0:
            engineer.save_run_data(metrics, state["cycle"])
            save_state()
        
        analyst.status = BotStatus.SEARCHING
        analyst.task_text = "Checking convergence"
        await broadcast_state()
        await asyncio.sleep(0.3)
        
        # ---- PHASE 4: All idle ----
        for bot in state["bots"].values():
            if bot.status in [BotStatus.CODE, BotStatus.EXECUTING, BotStatus.THINKING, BotStatus.READING, BotStatus.SEARCHING]:
                bot.status = BotStatus.IDLE
                bot.task_text = "Coffee break ☕"
        
        await broadcast_state()
        
        # Pace
        elapsed = time.time() - cycle_start
        sleep_time = max(0.5, 3.0 - elapsed)
        await asyncio.sleep(sleep_time)


# ---- HTTP/Server setup ----
if HAS_FASTAPI:
    app = FastAPI()
    
    @app.get("/")
    async def root():
        return FileResponse(OFFICE_PATH)
    
    @app.get("/api/state")
    async def get_state():
        return _build_office_state()
    
    @app.get("/api/bots/{bot_id}")
    async def get_bot(bot_id: str):
        if bot_id not in state["bots"]:
            return {"error": "bot not found"}, 404
        return state["bots"][bot_id].to_dict()
    
    @app.post("/api/bots/{bot_id}/command")
    async def bot_command(bot_id: str, payload: Dict[str, Any]):
        if bot_id not in state["bots"]:
            return {"error": "bot not found"}, 404
        
        command = payload.get("command")
        bot = state["bots"][bot_id]
        
        if command == "approve":
            if bot.status == BotStatus.NEEDS_APPROVAL:
                bot.set_status(BotStatus.IDLE, "Approved — resuming")
            else:
                bot.set_status(BotStatus.IDLE, "Approved")
            await broadcast_state()
            return {"status": "ok", "bot": bot.to_dict()}
        
        elif command == "reset":
            bot.set_status(BotStatus.IDLE, "Reset by user")
            await broadcast_state()
            return {"status": "ok", "bot": bot.to_dict()}
        
        elif command == "simulate":
            bot.set_status(BotStatus.EXECUTING, "Simulating...")
            await broadcast_state()
            # Simulate brief work then idle
            await asyncio.sleep(1.5)
            bot.set_status(BotStatus.IDLE, "Simulation complete")
            await broadcast_state()
            return {"status": "ok", "bot": bot.to_dict()}
        
        else:
            return {"error": f"unknown command: {command}"}, 400
    
    @app.websocket("/ws")
    async def websocket_endpoint(ws: WebSocket):
        await ws.accept()
        ws_connections.append(ws)
        # Send initial state
        try:
            await ws.send_text(json.dumps({
                "type": "state_update",
                "bots": {k: v.to_dict() for k, v in state["bots"].items()},
                "cycle": state["cycle"],
                "best_pac": state["best_pac"] if state["best_pac"] != float("inf") else None,
                "status": state["status"]
            }))
        except Exception:
            pass
        try:
            while True:
                data = await ws.receive_text()
                # Handle bot updates from frontend (legacy format)
                if data.startswith("update_bot:"):
                    bot_id, payload_str = data.split(":", 1)
                    updates = json.loads(payload_str)
                    if bot_id in state["bots"]:
                        bot = state["bots"][bot_id]
                        if "status" in updates:
                            bot.status = updates["status"]
                        if "taskText" in updates:
                            bot.task_text = updates["taskText"]
                        await broadcast_state()
                # Handle JSON commands from frontend (approve/reset/simulate)
                else:
                    try:
                        msg = json.loads(data)
                        msg_type = msg.get("type")
                        bot_id = msg.get("botId")
                        
                        if msg_type in ("approve", "reset", "simulate") and bot_id in state["bots"]:
                            bot = state["bots"][bot_id]
                            
                            if msg_type == "approve":
                                if bot.status == BotStatus.NEEDS_APPROVAL:
                                    bot.set_status(BotStatus.IDLE, "Approved — resuming")
                                else:
                                    bot.set_status(BotStatus.IDLE, "Approved")
                            
                            elif msg_type == "reset":
                                bot.set_status(BotStatus.IDLE, "Reset by user")
                            
                            elif msg_type == "simulate":
                                bot.set_status(BotStatus.EXECUTING, "Simulating...")
                                await broadcast_state()
                                await asyncio.sleep(1.5)
                                bot.set_status(BotStatus.IDLE, "Simulation complete")
                            
                            await broadcast_state()
                    except json.JSONDecodeError:
                        pass
        except Exception:
            if ws in ws_connections:
                ws_connections.remove(ws)
    
    @app.get("/api/stop")
    async def stop_swarm():
        state["status"] = "stopping"
        save_state()
        save_snapshot(_build_office_state())
        return {"status": "stopping"}
    
    @app.get("/api/logs/{bot_id}")
    async def get_bot_logs(bot_id: str):
        log_file = LOG_DIR / f"{bot_id}.log"
        if log_file.exists():
            lines = log_file.read_text().splitlines()[-50:]
            return {"bot_id": bot_id, "lines": lines}
        return {"bot_id": bot_id, "lines": []}

    @app.get("/api/bots/{bot_id}")
    async def get_bot(bot_id: str):
        if bot_id not in state["bots"]:
            return {"error": "bot not found"}, 404
        return state["bots"][bot_id].to_dict()

    @app.post("/api/bots/{bot_id}/command")
    async def post_bot_command(bot_id: str, cmd: Dict[str, Any]):
        if bot_id not in state["bots"]:
            return {"error": "bot not found"}, 404
        bot = state["bots"][bot_id]
        if "status" in cmd:
            try:
                bot.status = BotStatus(cmd["status"])
            except ValueError:
                return {"error": "invalid status"}, 400
        if "taskText" in cmd:
            bot.task_text = cmd["taskText"]
        await broadcast_state()
        return {"status": "ok"}

    def main():
        init_bots()
        store = StateStore(STATE_STORE_FILE)
        # Start state persist loop (1s interval)
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.create_task(swarm_loop())
        loop.create_task(state_persist_loop(store, lambda: {
            "cycle": state["cycle"],
            "best_pac": state["best_pac"] if state["best_pac"] != float("inf") else None,
            "status": state["status"],
            "started_at": state["started_at"],
            "bots": {k: v.to_dict() for k, v in state["bots"].items()}
        }))
        print(f"🏢 SwarmDesk starting on port 8090")
        print(f"   Office: http://localhost:8090")
        print(f"   API:    http://localhost:8090/api/state")
        print(f"   WS:     ws://localhost:8090/ws")
        print(f"   Store:  {STATE_STORE_FILE}")
        
        # Start swarm loop
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.create_task(swarm_loop())
        global _snapshot_task
        _snapshot_task = loop.create_task(_snapshot_loop())
        uvicorn.run(app, host="0.0.0.0", port=8090, log_level="warning")

else:
    def main():
        init_bots()
        print("⚠️  Running without FastAPI. Use: pip install fastapi uvicorn")
        print("   Falling back to basic HTTP server")
        # Basic fallback
        import http.server, threading
        
        class SwarmHandler(http.server.SimpleHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/":
                    self.path = "/office.html"
                    super().do_GET()
                elif self.path == "/api/state":
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps(_build_office_state()).encode())
                else:
                    super().do_GET()
            
            def do_POST(self):
                if self.path.startswith("/api/bots/") and self.path.endswith("/command"):
                    # Simple fallback for REST commands
                    self.send_response(501)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps({"error": "REST API requires FastAPI"}).encode())
                else:
                    self.send_response(404)
                    self.end_headers()
        
        # Run swarm in thread
        def run_swarm():
            import time
            state["status"] = "running"
            state["started_at"] = datetime.now().isoformat()
            engineer = state["bots"]["engineer"]
            cfa_agent = engineer.get_agent()
            input_seq = list(range(10))
            goals = [i % 4 for i in input_seq]
            while state["status"] == "running":
                state["cycle"] += 1
                engineer.status = BotStatus.EXECUTING
                engineer.task_text = f"Running 5 CFA episodes (cycle {state['cycle']})"
                for ep in range(5):
                    result = cfa_agent.run_episode(input_seq, goals)
                metrics = cfa_agent.get_metrics_summary()
                current_pac = metrics.get("mean_pac", state["best_pac"])
                if current_pac < state["best_pac"]:
                    state["best_pac"] = current_pac
                    state["bots"]["analyst"].log(f"NEW BEST PAC: {current_pac:.6f}")
                for bot in state["bots"].values():
                    bot.status = BotStatus.IDLE
                    bot.task_text = "Coffee break ☕"
                time.sleep(1)

        threading.Thread(target=run_swarm, daemon=True).start()
        server = http.server.HTTPServer(("0.0.0.0", 8090), SwarmHandler)
        print(f"🏢 SwarmDesk on http://localhost:8090")
        print(f"   Store:  {STATE_STORE_FILE}")
        server.serve_forever()


if __name__ == "__main__":
    main()