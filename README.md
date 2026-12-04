# SwarmDesk — Autonomous CFA Research Swarm

SwarmDesk is a live, browser-based dashboard for the **Conserved-Field Agent (CFA)** research swarm.  
Six specialized bots collaborate in a virtual office to continuously run CFA experiments, search literature, analyze convergence, and self-improve — all visualized in real time.

## Quickstart

```bash
# 1. Clone & install
git clone https://github.com/pavanbabuk/swarm-desk.git
cd swarm-desk
pip install -r requirements.txt

# 2. Run the server
python3 app.py

# 3. Open the office
open http://localhost:8090
```

The office UI shows six bots moving between zones (Code Desk, Research Library, Sync Table, Coffee Lounge, Alert Corner) as they progress through the CFA research cycle.

---

## Architecture

| Bot | Role | Color |
|-----|------|-------|
| `architect` | Coordinator — plans experiment cycles | `#ff6b9d` |
| `engineer` | CFA Runner — executes 5 episodes/cycle | `#4ecdc4` |
| `analyst` | Data Scientist — processes PAC metrics | `#ffe66d` |
| `researcher` | Online Research — searches arXiv for CFA papers | `#c084fc` |
| `maintenance` | Cleanup — archives old runs | `#95e1d3` |
| `self_improver` | Self-Optimization — analyzes convergence & improves | `#f472b6` |

**State persistence:**
- `state.json` — lightweight checkpoint every 5 cycles
- `state_store/snapshots/` — full JSON snapshots every 5 seconds (1-hour rolling retention)

---

## WebSocket API (`/ws`)

The office UI connects via WebSocket for real-time updates.

### Inbound (Client → Server)

**Legacy format** (plain text, still supported):
```
update_bot:<bot_id>:{"status": "<BotStatus>", "taskText": "..."}
```

**JSON commands** (new, used by office UI buttons):
```json
{ "type": "approve", "botId": "architect" }
{ "type": "reset",   "botId": "engineer"  }
{ "type": "simulate", "botId": "analyst"  }
```

| Command | Effect |
|---------|--------|
| `approve` | Clears `NEEDS_APPROVAL` → `IDLE` (or `IDLE` → `IDLE` with "Approved" task text) |
| `reset`   | Forces bot to `IDLE` with "Reset by user" |
| `simulate` | Sets bot to `EXECUTING` for 1.5s, then back to `IDLE` |

### Outbound (Server → Client)

```json
{
  "type": "state_update",
  "cycle": 42,
  "best_pac": 0.003141,
  "status": "running",
  "bots": {
    "architect": { "id": "architect", "name": "Architect", "color": "#ff6b9d", "role": "Coordinator", "status": "thinking", "taskText": "Cycle 42: Planning experiment", "x": 152.3, "y": 98.7, "targetX": 155.0, "targetY": 100.0, "logLines": [...] },
    ...
  }
}
```

**Field reference:**
| Field | Type | Description |
|-------|------|-------------|
| `type` | string | Always `"state_update"` |
| `cycle` | int | Global swarm cycle counter |
| `best_pac` | float\|null | Lowest PAC residual achieved (null if none) |
| `status` | string | `"stopped"`, `"running"`, or `"stopping"` |
| `bots` | object | Map of bot_id → bot state (see below) |

**Bot state object:**
| Field | Type | Description |
|-------|------|-------------|
| `id` | string | Bot identifier |
| `name` | string | Display name |
| `color` | string | Hex color |
| `role` | string | Role description |
| `status` | string | One of: `idle`, `coding`, `executing`, `thinking`, `reading`, `searching`, `collaborating`, `needs_approval`, `error` |
| `taskText` | string | Current activity description |
| `x`, `y` | float | Current canvas position |
| `targetX`, `targetY` | float | Target position (lerp destination) |
| `logLines` | string[] | Last 20 log entries |

---

## REST API

Base URL: `http://localhost:8090/api`

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/state` | Full office state (same payload as WS `state_update`) |
| `GET` | `/bots/{bot_id}` | Single bot state |
| `POST` | `/bots/{bot_id}/command` | Send command to a bot |
| `GET` | `/logs/{bot_id}` | Last 50 log lines for a bot |
| `GET` | `/stop` | Gracefully stop the swarm |

### `GET /api/state`

Returns the complete office state.

```bash
curl http://localhost:8090/api/state
```

Response: same as WS `state_update` payload.

### `GET /api/bots/{bot_id}`

Returns a single bot's state.

```bash
curl http://localhost:8090/api/bots/engineer
```

Response: bot state object (see above).

### `POST /api/bots/{bot_id}/command`

Sends a command to a specific bot. Mirrors the WS JSON commands.

```bash
# Approve a bot waiting for approval
curl -X POST http://localhost:8090/api/bots/architect/command \
  -H "Content-Type: application/json" \
  -d '{"command": "approve"}'

# Reset a bot to idle
curl -X POST http://localhost:8090/api/bots/engineer/command \
  -H "Content-Type: application/json" \
  -d '{"command": "reset"}'

# Simulate work on a bot
curl -X POST http://localhost:8090/api/bots/analyst/command \
  -H "Content-Type: application/json" \
  -d '{"command": "simulate"}'
```

**Request body:**
```json
{ "command": "approve" | "reset" | "simulate" }
```

**Response:**
```json
{ "status": "ok", "bot": { ...bot state... } }
```

**Errors:**
- `404` — bot not found
- `400` — unknown command

### `GET /api/logs/{bot_id}`

Returns the last 50 log lines from the bot's log file.

```bash
curl http://localhost:8090/api/logs/engineer
```

### `GET /api/stop`

Sets swarm status to `stopping`, saves state, and exits the loop.

```bash
curl http://localhost:8090/api/stop
```

---

## Files

```
swarm-desk/
├── app.py              # FastAPI server + swarm loop + REST + WS
├── state_store.py      # JSON snapshot persistence (5s cadence, 1h rolling)
├── state_store/
│   ├── snapshots/      # Auto-generated snapshot files
│   └── .gitkeep        # Keeps directory in git
├── office.html         # Live office UI (Tailwind + vanilla JS)
├── requirements.txt    # fastapi, uvicorn, numpy, requests
├── state.json          # Lightweight checkpoint (every 5 cycles)
├── logs/               # Per-bot log files (git-tracked, not committed)
└── bots/               # Bot implementations
    ├── base.py
    ├── architect.py
    ├── engineer.py
    ├── analyst.py
    ├── researcher.py
    ├── maintenance.py
    └── self_improver.py
```

---

## Requirements

- Python 3.10+
- `fastapi`, `uvicorn`, `numpy`, `requests` (see `requirements.txt`)

No additional dependencies for P2 hardening — only stdlib + existing deps.

---

## Development

```bash
# Syntax check all Python files
python3 -c 'import ast,glob; [ast.parse(open(f).read()) for f in glob.glob("*.py")]'

# Run on alternate port for testing
python3 -m uvicorn app:app --port 8099
```

---

## License

MIT