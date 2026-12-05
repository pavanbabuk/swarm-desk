"""Researcher Bot — searches online for CFA-related papers and ideas."""
import html
import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import Optional

from .base import BaseBot, BotStatus

ARXIV_NAMESPACE = "http://www.w3.org/2005/Atom"
ARXIV_ENDPOINT = "https://export.arxiv.org/api/query"
USER_AGENT = "SwarmDesk-Researcher/1.0"


def _text(element: Optional[ET.Element], default: str = "") -> str:
    """Return normalized text from an XML element."""
    if element is None or element.text is None:
        return default
    return re.sub(r"\s+", " ", html.unescape(element.text)).strip()


def parse_arxiv_feed(payload: str, limit: int = 5) -> list[dict]:
    """Parse an arXiv Atom response into stable, concise paper records."""
    if limit < 1:
        return []
    root = ET.fromstring(payload)
    entries = root.findall(f"{{{ARXIV_NAMESPACE}}}entry")
    papers = []
    for entry in entries[:limit]:
        paper_id = _text(entry.find(f"{{{ARXIV_NAMESPACE}}}id"))
        title = _text(entry.find(f"{{{ARXIV_NAMESPACE}}}title"))
        if not title or not paper_id:
            continue
        papers.append({
            "title": title,
            "abstract": _text(entry.find(f"{{{ARXIV_NAMESPACE}}}summary"))[:400],
            "id": paper_id,
            "published": _text(entry.find(f"{{{ARXIV_NAMESPACE}}}published")),
        })
    return papers


class ResearcherBot(BaseBot):
    """Searches arXiv and GitHub for conservation-law AI research."""

    def __init__(self, bot_id, name, color, role):
        super().__init__(bot_id, name, color, role)
        self.findings_file = Path(__file__).parent.parent / "research_findings.json"
        self.findings = self._load_findings()
        self.researched = self._finding_keys(self.findings)
        self._llm = None

    def _load_findings(self) -> list[dict]:
        """Load prior findings while treating a missing/corrupt file as empty."""
        try:
            with open(self.findings_file, encoding="utf-8") as f:
                findings = json.load(f)
            return findings if isinstance(findings, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    @staticmethod
    def _finding_keys(findings: list[dict]) -> set[str]:
        keys = set()
        for finding in findings:
            if finding.get("source") == "arxiv":
                key = finding.get("paper", {}).get("id")
            elif finding.get("source") == "github":
                key = finding.get("repo")
            else:
                key = None
            if key:
                keys.add(key)
        return keys

    def _add_finding(self, finding: dict, key: str) -> bool:
        """Append a finding only once across repeated research cycles."""
        if not key or key in self.researched:
            return False
        self.findings.append(finding)
        self.researched.add(key)
        return True

    def _fetch_papers(self, query: str) -> list[dict]:
        params = urllib.parse.urlencode({
            "search_query": f"all:{query}",
            "start": 0,
            "max_results": 5,
        })
        url = f"{ARXIV_ENDPOINT}?{params}"
        self.log(f"Querying arXiv: {url[:80]}...")
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return parse_arxiv_feed(resp.read().decode("utf-8"))

    async def _get_llm(self):
        if self._llm is None:
            from llm_client import LLMClient
            self._llm = LLMClient(model="claude-sonnet-4-5")
        return self._llm

    def schedule_daily_fetch(self, query: str = "conservation law neural networks physics-informed"):
        """Fetch, summarize, and propose experiments for newly found papers."""
        try:
            papers = self._fetch_papers(query)
        except (ET.ParseError, OSError, ValueError) as e:
            self.log(f"arXiv search failed: {str(e)[:60]}")
            return []

        added = 0
        for paper in papers[:3]:
            summary = self._summarize_paper(paper)
            experiment = self._propose_experiment(paper, summary)
            if self._add_finding({
                "source": "arxiv",
                "query": query,
                "paper": paper,
                "summary": summary,
                "experiment": experiment,
                "timestamp": datetime.utcnow().isoformat(),
            }, paper["id"]):
                added += 1
        if added:
            self.save_findings()
        self.log(f"Found {len(papers)} papers on arXiv ({added} new)")
        return papers

    def _summarize_paper(self, paper: dict) -> str:
        """Summarize a paper into a concise idea and experiment context."""
        abstract = paper.get("abstract", "")
        concepts = [
            phrase for phrase in ["neural network", "physics-informed", "conservation law", "PAC learning", "CFA"]
            if phrase.lower() in abstract.lower()
        ]
        concept_str = ", ".join(dict.fromkeys(concepts)) if concepts else "ML for physics"
        return f"{paper.get('title', 'Untitled')}: {abstract[:100]}... Key idea: {concept_str}."

    def _propose_experiment(self, paper: dict, summary: str) -> dict:
        """Propose a reproducible baseline experiment from a paper summary."""
        return {
            "hypothesis": f"Paper suggests {paper.get('title', 'approach')} may improve CFA PAC.",
            "config": {
                "seed": int(time.time()),
                "n_modules": 3,
                "module_dim": 64,
                "lr": 0.01,
                "epochs": 100,
                "paper_id": paper.get("id", ""),
            },
            "metric": "mean_pac",
            "summary": summary,
        }

    async def summarize_paper_llm(self, paper: dict) -> dict:
        """LLM-powered paper summarization — extract key ideas and actionable experiments."""
        self.set_status(BotStatus.THINKING, f"LLM summarizing: {paper.get('title', '')[:40]}...")
        llm = await self._get_llm()
        
        system = (
            "You are the Researcher Bot. Given a research paper, extract: "
            "1) key_idea: 1-sentence core contribution "
            "2) conservation_relevance: how it relates to PAC / conservation-law learning "
            "3) actionable_experiment: a concrete CFA experiment config {lr, n_modules, module_dim, epochs, note} "
            "4) risk: what could go wrong. "
            "Respond as JSON."
        )
        user = json.dumps(paper, indent=2)
        result = await llm.ask_json(system, user, temperature=0.3)
        
        if result:
            self.log(f"LLM summary: {str(result.get('key_idea', ''))[:60]}")
        return result

    def propose_experiment(self, query: str) -> Path:
        """Write an experiment proposal to research/proposals/."""
        proposals_dir = Path(__file__).parent.parent / "research" / "proposals"
        proposals_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        safe_query = re.sub(r"[^A-Za-z0-9_-]+", "_", query).strip("_") or "query"
        path = proposals_dir / f"proposal_{safe_query}_{timestamp}.json"
        paper = {"title": query, "abstract": "", "id": "", "published": ""}
        summary = self._summarize_paper(paper)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self._propose_experiment(paper, summary), f, indent=2)
        self.log(f"Experiment proposal written: {path}")
        return path

    def do_research(self, query: str = "conservation law neural networks physics-informed"):
        """Search arXiv and persist only papers not previously seen."""
        self.set_status(BotStatus.SEARCHING, f"Searching: {query[:40]}...")
        try:
            papers = self._fetch_papers(query)
            added = 0
            for paper in papers:
                if self._add_finding({
                    "source": "arxiv",
                    "query": query,
                    "paper": paper,
                    "timestamp": datetime.utcnow().isoformat(),
                }, paper["id"]):
                    added += 1
                    self.log(f"  • {paper['title'][:60]}")
            if added:
                self.save_findings()
            self.log(f"Found {len(papers)} papers on arXiv ({added} new)")
            return added
        except (ET.ParseError, OSError, ValueError) as e:
            self.log(f"arXiv search failed: {str(e)[:60]}")
            self.set_status(BotStatus.ERROR, f"Search error: {str(e)[:30]}")
            return 0

    def search_github(self, query: str = "conserved field agent OR PAC residual physics AI"):
        """Search GitHub and persist only repositories not previously seen."""
        self.set_status(BotStatus.SEARCHING, f"GitHub: {query[:30]}...")
        repos = []
        try:
            params = urllib.parse.urlencode({"q": query, "per_page": 5, "sort": "stars"})
            url = f"https://api.github.com/search/repositories?{params}"
            req = urllib.request.Request(url, headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/vnd.github.v3+json",
            })
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            repos = data.get("items", []) if isinstance(data, dict) else []
            added = 0
            for repo in repos[:3]:
                name = repo.get("full_name")
                if self._add_finding({
                    "source": "github",
                    "repo": name,
                    "stars": repo.get("stargazers_count", 0),
                    "url": repo.get("html_url", ""),
                    "timestamp": datetime.utcnow().isoformat(),
                }, name):
                    added += 1
                    self.log(f"  • {name} ({repo.get('stargazers_count', 0)}★)")
            if added:
                self.save_findings()
            self.log(f"Found {len(repos)} GitHub repos ({added} new)")
            return added
        except (OSError, ValueError, TypeError) as e:
            self.log(f"GitHub search failed: {str(e)[:60]}")
            return 0

    def save_findings(self):
        """Persist research findings for the next scheduled cycle."""
        self.findings_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.findings_file, "w", encoding="utf-8") as f:
            json.dump(self.findings, f, indent=2)
