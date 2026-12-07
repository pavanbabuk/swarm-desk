"""
SwarmDesk — Autonomous CFA Research Swarm with Live Office UI
Phase 1: Harden the Loop

Features:
- Structured experiment logging (JSONL, bounded rotation)
- Best PAC + config persistence (survive restarts)
- Bot ↔ CFA bidirectional commands (thread-safe queue, GET /api/commands)
- Watchdog auto-restart with exponential backoff

Command Protocol:
- Commands are enqueued via POST /api/bots/{bot_id}/command or WebSocket "command:"
- CFA runner polls GET /api/commands to drain queue
- Command schema: { "name": str, "bot_id": str, "timestamp": str, "payload": dict }
- The CFA runner (EngineerBot) executes commands and returns results via its own API
"""

import asyncio, json, time, logging, os, sys, argparse, signal
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, List
import threading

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
from state_store import StateStore, state_persist_loop

# Experiment logger
from experiment_log import ExperimentLogger, get_cycle_seed, cfa_config_to_dict

# Watchdog
from watchdog import Watchdog

# Office path
OFFICE_PATH = Path(__file__).parent / "office.html"
LOG_DIR = Path(__file__).parent / "logs"
STATE_FILE = Path(__file__).parent / "state.json"
STATE_STORE_FILE = Path(__file__).parent / "state_snapshots.json"
EXPERIMENT_LOG_DIR = Path(__file__).parent / "experiment_log"
LOG_DIR.mkdir(exist_ok=True)
EXPERIMENT_LOG_DIR.mkdir(exist_ok=True)

# Global state
state = {
    "bots": {},
    "cycle": 0,
    "best_pac": float("inf"),
    "started_at": None,
    "status": "stopped",
    "pac_history": [],
    "last_metrics": {}
}

# WebSocket connections
ws_connections: list = []

# Command queue (thread-safe: deque + lock)
command_queue: deque = deque()
command_lock = threading.Lock()


async def broadcast_state():
    """Send current state to all connected WebSocket clients."""
    payload = json.dumps({
        "type": "state_update",
        "bots": {k: v.to_dict() for k, v in state["bots"].items()},
        "cycle": state["cycle"],
        "best_pac": state["best_pac"] if state["best_pac"] != float("inf") else None,
        "status": state["status"],
        "pac_history": state.get("pac_history", [])[-30:]
    })
    dead = []
    for ws in ws_connections:
        try:
            await ws.send_text(payload)
        except Exception:
            dead.append(ws)
    for d in dead:
        if d in ws_connections:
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
    # Load best PAC + config from disk
    store = StateStore(STATE_STORE_FILE)
    loaded = store.load_config()
    if loaded:
        best_pac, config = loaded
        if best_pac < state["best_pac"]:
            state["best_pac"] = best_pac
            # TODO: apply config to CFA agent if needed
            print(f"📂 Loaded best PAC {best_pac:.6f} from config_best.json")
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

    # Experiment logger
    logger = ExperimentLogger(EXPERIMENT_LOG_DIR)

    while state["status"] == "running":
        cycle_start = time.time()
        state["cycle"] += 1

        # Per-cycle seed
        seed = get_cycle_seed(state["cycle"], base_seed=42)

        try:
            # ---- PHASE 1: ARCHITECT plans (LLM-powered) ----
            architect.status = BotStatus.THINKING
            architect.task_text = f"Cycle {state['cycle']}: LLM planning experiment"
            architect.log(f"Cycle {state['cycle']} starting — LLM planning")
            await broadcast_state()

            # Get LLM plan
            recent_pacs = [m.get("mean_pac", 0) for m in state.get("pac_history", [])[-20:]]
            llm_plan = await architect.plan_experiment_llm(
                best_pac=state["best_pac"],
                cycles=state["cycle"],
                metrics=state.get("last_metrics", {}),
                recent_trend=recent_pacs
            )
            if llm_plan:
                architect.log(f"LLM plan: lr={llm_plan.get('lr')}, n_modules={llm_plan.get('n_modules')}, module_dim={llm_plan.get('module_dim')}, note={str(llm_plan.get('note',''))[:40]}")
            else:
                llm_plan = architect.plan_experiment(seed, state["cycle"])
                architect.log(f"Heuristic plan: lr={llm_plan.get('lr')}, n_modules={llm_plan.get('n_modules')}")

            # Apply LLM plan to engineer's agent
            n_modules_before = cfa_agent.n_modules
            module_dim_before = cfa_agent.module_dim
            if "lr" in llm_plan:
                cfa_agent.lr = float(llm_plan["lr"])
            if "n_modules" in llm_plan:
                cfa_agent.n_modules = int(llm_plan["n_modules"])
            if "module_dim" in llm_plan:
                cfa_agent.module_dim = int(llm_plan["module_dim"])
            # Resize weights if dimensions changed
            if hasattr(cfa_agent, "_resize_weights") and (cfa_agent.n_modules != n_modules_before or cfa_agent.module_dim != module_dim_before):
                cfa_agent._resize_weights()
                architect.log(f"Resized agent: n_modules={cfa_agent.n_modules}, module_dim={cfa_agent.module_dim}")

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

            # Self-improver occasionally (LLM-powered)
            if state["cycle"] % 30 == 0:
                improver.status = BotStatus.THINKING
                improver.task_text = "LLM analyzing convergence patterns"
                improver.log(f"Evaluating LLM improvement strategies (best PAC: {state['best_pac']:.4f})")
                try:
                    recent_pacs = [m.get("mean_pac", 0) for m in state.get("pac_history", [])[-20:]]
                    llm_config = await improver.improve_llm(engineer, state["best_pac"], recent_pacs, state.get("last_metrics", {}))
                    if llm_config:
                        improver.log(f"LLM improve: lr={llm_config.get('engineer_lr')}, reset={llm_config.get('reset_weights')}")
                    improver.status = BotStatus.CODE
                    improver.task_text = "Applying LLM optimizations"
                except Exception as e:
                    improver.log(f"LLM improve failed: {e}")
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
                # Persist best PAC + config
                store = StateStore(STATE_STORE_FILE)
                config_dict = cfa_config_to_dict(cfa_agent.config) if hasattr(cfa_agent, 'config') else {
                    "n_modules": cfa_agent.n_modules,
                    "module_dim": cfa_agent.module_dim,
                    "lr": cfa_agent.lr,
                    "fallback": "FastStableAgent"
                }
                store.save_config(state["best_pac"], config_dict)
                if current_pac <= 0.001:
                    analyst.log("🏆 BREAKTHROUGH! PAC <= 0.001 achieved!")
                    for bot in state["bots"].values():
                        bot.status = BotStatus.COLLABORATING
                        bot.task_text = "🎉 BREAKTHROUGH!"
                    await broadcast_state()
                    await asyncio.sleep(3)
            else:
                analyst.log(f"PAC: {current_pac:.6f} (best: {state['best_pac']:.6f})")

            # Log experiment
            logger.log(
                cycle=state["cycle"],
                pac=current_pac,
                best_pac=state["best_pac"],
                hyperparams=cfa_config_to_dict(cfa_agent.config) if hasattr(cfa_agent, 'config') else {
                    "n_modules": cfa_agent.n_modules,
                    "module_dim": cfa_agent.module_dim,
                    "lr": cfa_agent.lr,
                    "fallback": "FastStableAgent"
                },
                seed=seed,
            )

            # Save run data
            if state["cycle"] % 5 == 0:
                engineer.save_run_data(metrics, state["cycle"])
                save_state()

            # LLM analysis
            analyst_llm_result = await analyst.analyze_llm(metrics, state["cycle"], recent_pacs)
            if analyst_llm_result:
                state["last_metrics"] = metrics
                # Apply LLM suggestions
                if analyst_llm_result.get("should_reset_weights") and state["cycle"] % 50 == 0:
                    cfa_agent.reset_weights()
                    analyst.log("LLM: weight reset applied")
                if analyst_llm_result.get("suggested_lr"):
                    cfa_agent.lr = float(analyst_llm_result["suggested_lr"])
                    analyst.log(f"LLM: lr set to {cfa_agent.lr}")

            # Always record PAC history (heuristic + LLM)
            pac_history = state.get("pac_history", [])
            pac_history.append({"mean_pac": current_pac, "cycle": state["cycle"]})
            state["pac_history"] = pac_history[-50:]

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

        except Exception as e:
            import traceback
            print(f"[swarm_loop] Cycle {state['cycle']} error: {e}")
            traceback.print_exc()
            # Set all bots to error state for visibility
            for bot in state["bots"].values():
                bot.status = BotStatus.ERROR
                bot.task_text = f"Cycle error: {str(e)[:40]}"
            await broadcast_state()
            await asyncio.sleep(1.0)

        # Pace
        elapsed = time.time() - cycle_start
        sleep_time = max(0.5, 3.0 - elapsed)
        await asyncio.sleep(sleep_time)


# ---- Command queue API ----
def enqueue_command(name: str, bot_id: str, payload: Optional[Dict[str, Any]] = None):
    """Enqueue a command for the CFA runner to poll."""
    cmd = {
        "name": name,
        "bot_id": bot_id,
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "payload": payload or {}
    }
    with command_lock:
        command_queue.append(cmd)


def drain_commands() -> List[Dict[str, Any]]:
    """Drain and return all queued commands."""
    with command_lock:
        cmds = list(command_queue)
        command_queue.clear()
        return cmds


# ---- HTTP/Server setup ----
if HAS_FASTAPI:
    app = FastAPI()

    @app.get("/")
    async def root():
        return FileResponse(OFFICE_PATH, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})

    @app.get("/api/state")
    async def get_state():
        return {
            "cycle": state["cycle"],
            "best_pac": state["best_pac"] if state["best_pac"] != float("inf") else None,
            "status": state["status"],
            "pac_history": state.get("pac_history", [])[-30:],
            "bots": {k: v.to_dict() for k, v in state["bots"].items()}
        }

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
                # Handle bot updates from frontend
                if data.startswith("update_bot:"):
                    bot_id, payload = data.split(":", 1)
                    updates = json.loads(payload)
                    if bot_id in state["bots"]:
                        bot = state["bots"][bot_id]
                        if "status" in updates:
                            bot.status = updates["status"]
                        if "taskText" in updates:
                            bot.task_text = updates["taskText"]
                        await broadcast_state()
                # Handle command enqueuing
                elif data.startswith("command:"):
                    try:
                        _, payload = data.split(":", 1)
                        cmd = json.loads(payload)
                        enqueue_command(cmd.get("name", "unknown"), cmd.get("bot_id", "unknown"), cmd.get("payload", {}))
                    except Exception as e:
                        print(f"[ws] command parse error: {e}")
        except Exception:
            ws_connections.remove(ws)

    @app.get("/api/stop")
    async def stop_swarm():
        state["status"] = "stopping"
        save_state()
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
        # Also enqueue for CFA runner
        enqueue_command(cmd.get("command", "bot_update"), bot_id, cmd)
        await broadcast_state()
        return {"status": "ok"}

    @app.get("/api/commands")
    async def get_commands():
        """Drain and return queued commands for CFA runner to poll."""
        return drain_commands()

    # Startup event to launch background tasks
    @app.on_event("startup")
    async def startup_event():
        init_bots()
        store = StateStore(STATE_STORE_FILE)
        # Start background tasks
        asyncio.create_task(swarm_loop())
        asyncio.create_task(state_persist_loop(store, lambda: {
            "cycle": state["cycle"],
            "best_pac": state["best_pac"] if state["best_pac"] != float("inf") else None,
            "status": state["status"],
            "started_at": state["started_at"],
            "bots": {k: v.to_dict() for k, v in state["bots"].items()}
        }))

    def main():
        parser = argparse.ArgumentParser(description="SwarmDesk CFA Research Swarm")
        parser.add_argument("--port", type=int, default=8099, help="Port to run on (default 8099)")
        parser.add_argument("--no-watchdog", action="store_true", help="Disable watchdog auto-restart")
        args = parser.parse_args()

        if not args.no_watchdog:
            # Watchdog spawns uvicorn as subprocess
            watchdog = Watchdog(
                command=[sys.executable, "-m", "uvicorn", "app:app", "--port", str(args.port)],
                max_restarts=10,
                window_seconds=600,
                base_delay=1.0,
                max_delay=32.0,
                log_path=LOG_DIR / "watchdog.log",
            )
            # Run watchdog in asyncio loop
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(watchdog.start())
            except KeyboardInterrupt:
                watchdog.stop()
            finally:
                loop.close()
        else:
            # Run uvicorn directly
            uvicorn.run(app, host="0.0.0.0", port=args.port, log_level="warning")  # type: ignore[reportPossiblyUnboundVariable]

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
                    self.wfile.write(json.dumps({
                        "cycle": state["cycle"],
                        "best_pac": state["best_pac"] if state["best_pac"] != float("inf") else None,
                        "status": state["status"],
                        "bots": {k: v.to_dict() for k, v in state["bots"].items()}
                    }).encode())
                else:
                    super().do_GET()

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