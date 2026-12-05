# SwarmDesk 🏢

Autonomous CFA research swarm with a live virtual-office UI. Six specialized bots run a continuous
experiment loop (plan → run CFA episodes → analyze → maintain → self-improve) while a 360×240
office visualization streams their state over WebSocket.

## Quick start

```bash
pip install -r requirements.txt
python3 app.py
```

| URL | What |
|---|---|
| `http://localhost:8090` | Virtual office UI |
| `http://localhost:8090/api/state` | Current swarm state (JSON) |
| `ws://localhost:8090/ws` | Live state broadcast (`state_update` messages) |
| `http://localhost:8090/api/stop` | Graceful stop |
| `http://localhost:8090/api/logs/{bot_id}` | Last 50 log lines for a bot |
| `http://localhost:8090/api/bots/{bot_id}` | One bot's current state |
| `POST /api/bots/{bot_id}/command` | Update a bot status or task text |

If FastAPI is not installed the server falls back to a basic `http.server` on the same port
(no WebSocket, no stop endpoint). Install with `pip install fastapi uvicorn` for the full stack.

## The six bots (`bots/`)

| Bot | Role | Color | What it does |
|---|---|---|---|
| `architect` | Coordinator | `#ff6b9d` | Plans each experiment cycle |
| `engineer` | CFA Runner | `#4ecdc4` | Runs 5 CFA episodes per cycle; logs run data |
| `analyst` | Data Scientist | `#ffe66d` | Tracks PAC metrics, flags new bests & breakthroughs (PAC ≤ 0.001) |
| `researcher` | Online Research | `#c084fc` | Every 20th cycle: searches arXiv for new CFA papers and stores normalized findings |
| `maintenance` | Cleanup | `#95e1d3` | Every 10th cycle: archives old runs |
| `self_improver` | Self-Optimization | `#f472b6` | Every 30th cycle: tunes engineer hyperparameters from convergence patterns |

Bots live in office zones (coding / research / sync / coffee / alert) defined in `bots/base.py`,
with status-driven movement on the office canvas.

## CFA agent

The engineer's agent (`bots/engineer.py`) tries `simulation/full_cfa.py` (the real
`ConservedFieldAgent`) first, and falls back to a built-in `FastStableAgent` if that module is
not available. Run data is saved to `/Users/pavankottu/conserved_field_agent/.runs` — see
"Integration with the real CFA" below for the live-office setup.

## Feeding state from outside (WebSocket client)

Connect to `ws://localhost:8090/ws` and send:

```
update_bot:<bot_id>:{"status": "executing", "taskText": "Running episode 42"}
```

The server applies the update, then broadcasts the full state back to all clients.
`continuous_swarm.py` in the `conserved-field-agent` repo ships a ready-made sender for this
(see PR #1 there):

```bash
cd conserved-field-agent && python continuous_swarm.py   # real CFA episodes
cd swarm_desk && python3 app.py                          # office on :8090
```

For HTTP clients, send a JSON body such as
`{"status":"executing","taskText":"Running episode 42"}` to the bot command endpoint.
Statuses must match the values in `bots/base.py`, and task text is limited to 200 characters.
Unknown bots and invalid commands return a non-2xx response instead of being reported as success.

## Persistence

- `state.json` — cycle count, best PAC, status, per-bot state (restored on start)
- `state_snapshots.json` — rolling one-hour history, written once per second while FastAPI is running
- `logs/<bot_id>.log` — per-bot log files (last 50 lines served by `/api/logs/{bot_id}`)
- `logs/` directory is auto-created at startup

The swarm and snapshot writer are started and stopped by FastAPI's application lifespan, so they
run on the same event loop as the server and are cleanly cancelled on shutdown.

Research results are written to `research_findings.json`. arXiv Atom feeds are parsed with their
namespace, titles and abstracts are normalized, and paper/repository IDs are deduplicated across
cycles so repeated scheduled searches do not grow the file with duplicate findings.

## Layout

```
app.py            FastAPI server + swarm loop (port 8090)
office.html       Virtual office UI (lerp movement, speech bubbles, status bar)
bots/             6 agent modules + shared base
requirements.txt  fastapi, uvicorn, numpy, requests
```
