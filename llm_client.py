"""LLM client for SwarmDesk bots.

Wraps the FreeLLMAP endpoint at http://127.0.0.1:31415/v1.
Each bot can call ask() or ask_json() to get LLM-powered decisions.
"""
import httpx
import json
import logging
from typing import Optional, Dict, Any, List

log = logging.getLogger(__name__)

class LLMClient:
    """Client for the local FreeLLMAP endpoint."""
    
    def __init__(
        self,
        base_url: str = "http://127.0.0.1:31415/v1",
        api_key: str = "freellmapi-0281e2223b3b1e0aed213f317819fe4508633de4557048e5",
        model: str = "auto",
        max_tokens: int = 2048,
        timeout: float = 30.0,
    ):
        self.base_url = base_url
        self.api_key = api_key
        self.model = model
        self.max_tokens = max_tokens
        self.timeout = timeout
        self._client = httpx.AsyncClient(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout,
        )
        self._call_count = 0
    
    async def close(self):
        await self._client.aclose()
    
    async def ask(
        self,
        system: str,
        user: str,
        temperature: float = 0.3,
        max_tokens: Optional[int] = None,
        response_format: Optional[str] = None,
    ) -> str:
        """Send a chat completion request, return the response text."""
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_tokens": max_tokens or self.max_tokens,
            "temperature": temperature,
        }
        if response_format:
            payload["response_format"] = {"type": response_format}
        
        try:
            resp = await self._client.post("/chat/completions", json=payload)
            resp.raise_for_status()
            data = resp.json()
            self._call_count += 1
            content = data["choices"][0]["message"]["content"]
            log.debug(f"[LLM #{self._call_count}] -> {content[:120]}...")
            return content
        except Exception as e:
            log.warning(f"[LLM] request failed: {e}")
            return ""
    
    async def ask_json(
        self,
        system: str,
        user: str,
        temperature: float = 0.1,
        max_tokens: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Send a chat completion, expect JSON response, return parsed dict."""
        system = system + "\nRespond with ONLY valid JSON. No markdown, no explanation."
        text = await self.ask(system, user, temperature=temperature, max_tokens=max_tokens)
        if not text:
            return {}
        # Strip markdown code blocks if present
        text = text.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            text = "\n".join(lines[1:-1] if lines[-1].startswith("```") else lines[1:])
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            log.warning(f"[LLM] JSON parse failed: {text[:200]}")
            return {}
    
    @property
    def calls(self) -> int:
        return self._call_count


# --- Singleton for all bots ---
_shared_client: Optional[LLMClient] = None

async def get_llm() -> LLMClient:
    """Get the shared LLM client instance."""
    global _shared_client
    if _shared_client is None:
        _shared_client = LLMClient()
    return _shared_client
