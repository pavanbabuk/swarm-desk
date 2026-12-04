"""Researcher Bot — searches online for CFA-related papers and ideas."""
import json, time, urllib.request, urllib.parse, re
from pathlib import Path
from .base import BaseBot, BotStatus

class ResearcherBot(BaseBot):
    """Searches arXiv and GitHub for conservation-law AI research."""
    
    def __init__(self, bot_id, name, color, role):
        super().__init__(bot_id, name, color, role)
        self.findings = []
        self.researched = set()
        self.findings_file = Path(__file__).parent.parent / "research_findings.json"
    
    def do_research(self, query: str = "conservation law neural networks physics-informed"):
        """Search arXiv API for relevant papers."""
        self.set_status(BotStatus.SEARCHING, f"Searching: {query[:40]}...")
        
        try:
            # arXiv API search
            encoded_query = urllib.parse.quote(query)
            url = f"http://export.arxiv.org/api/query?search_query=all:{encoded_query}&start=0&max_results=5"
            
            self.log(f"Querying arXiv: {url[:80]}...")
            
            # Fetch (with timeout)
            req = urllib.request.Request(url, headers={"User-Agent": "SwarmDesk-Researcher/1.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = resp.read().decode("utf-8")
            
            # Parse XML response
            entries = re.findall(r'<entry>(.*?)</entry>', data, re.DOTALL)
            papers = []
            for entry in entries:
                title = re.search(r'<title>(.*?)</title>', entry, re.DOTALL)
                summary = re.search(r'<summary>(.*?)</summary>', entry, re.DOTALL)
                link = re.search(r'<id>(.*?)</id>', entry)
                published = re.search(r'<published>(.*?)</published>', entry)
                
                if title:
                    papers.append({
                        "title": title.group(1).strip(),
                        "abstract": summary.group(1).strip()[:200] if summary else "",
                        "id": link.group(1) if link else "",
                        "published": published.group(1) if published else ""
                    })
            
            if papers:
                self.log(f"Found {len(papers)} papers on arXiv")
                for p in papers[:3]:
                    self.log(f"  • {p['title'][:60]}")
                    self.findings.append({
                        "source": "arxiv",
                        "query": query,
                        "paper": p,
                        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S")
                    })
                self.save_findings()
                return len(papers)
            else:
                self.log("No papers found")
                return 0
                
        except Exception as e:
            self.log(f"arXiv search failed: {str(e)[:60]}")
            self.set_status(BotStatus.ERROR, f"Search error: {str(e)[:30]}")
            return 0
    
    def search_github(self, query: str = "conserved field agent OR PAC residual physics AI"):
        """Search GitHub for relevant repos."""
        self.set_status(BotStatus.SEARCHING, f"GitHub: {query[:30]}...")
        
        try:
            encoded_query = urllib.parse.quote(query)
            url = f"https://api.github.com/search/repositories?q={encoded_query}&per_page=5&sort=stars"
            req = urllib.request.Request(url, headers={
                "User-Agent": "SwarmDesk-Researcher/1.0",
                "Accept": "application/vnd.github.v3+json"
            })
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            
            repos = data.get("items", [])
            if repos:
                self.log(f"Found {len(repos)} GitHub repos")
                for repo in repos[:3]:
                    self.log(f"  • {repo['full_name']} ({repo['stargazers_count']}★)")
                    self.findings.append({
                        "source": "github",
                        "repo": repo["full_name"],
                        "stars": repo["stargazers_count"],
                        "url": repo["html_url"],
                        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S")
                    })
                self.save_findings()
            
        except Exception as e:
            self.log(f"GitHub search failed: {str(e)[:60]}")
        
        return len(repos) if 'repos' in dir() else 0
    
    def save_findings(self):
        """Persist research findings."""
        with open(self.findings_file, "w") as f:
            json.dump(self.findings, f, indent=2)
