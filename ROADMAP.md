# SwarmDesk + CFA Roadmap

## Phase 1: Harden the Loop (Week 1-2)
- [ ] Persist best PAC + config to disk (survive restarts)
- [ ] Structured experiment logging (JSONL: cycle, PAC, hyperparams, seed)
- [ ] Bot ↔ CFA bidirectional commands (approve/reset/simulate affect CFA runs)
- [ ] Auto-restart on failure (watchdog)

## Phase 2: Research Automation (Week 2-4)
- [ ] Researcher bot → arXiv/search (daily paper fetch, summarize, propose experiments)
- [ ] Architect bot → generates new CFA configs (hyperparam sweeps, ablation variants)
- [ ] Analyst bot → statistical analysis (trend detection, significance tests, convergence plots)
- [ ] Self-Improver bot → modifies own code (prompt → patch → test → commit)

## Phase 3: Scale & Publish (Month 2+)
- [ ] Kaggle/Colab runner (push best configs to GPU, pull results)
- [ ] Paper draft generator (LaTeX from experiment logs + templates)
- [ ] Multi-swarm coordination (multiple CFA instances, shared memory)
- [ ] Web dashboard (historical runs, PAC curves, bot activity timeline)

## Phase 4: CFA-Specific Breakthroughs
| Target | Current | Goal |
|--------|---------|------|
| PAC residual | ~0.18 | < 1e-4 |
| Episode time | ~0.4s/ep | < 0.1s/ep |
| Convergence | Monotonic | Provable stability |

---

## Branch Strategy

| Phase | Branch | Base |
|-------|--------|------|
| Phase 1 | `phase/1-harden-loop` | `main` |
| Phase 2 | `phase/2-research-automation` | `main` |
| Phase 3 | `phase/3-scale-publish` | `main` |
| Phase 4 | `phase/4-cfa-breakthroughs` | `main` |

Each phase gets its own branch. Agents work in parallel. PRs merge back to `main` when complete.