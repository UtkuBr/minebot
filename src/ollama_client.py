from __future__ import annotations

import json
import os

import requests


class OllamaClient:
    """Ollama REST API istemcisi."""

    def __init__(self, base_url: str, timeout_seconds: int = 180) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.session = requests.Session()

    def chat_stream(
        self,
        model: str,
        messages: list[dict],
        max_tokens: int,
        keep_alive: str = "10m",
    ):
        """/api/chat üzerinden token token cevap üretir; <think> çıktısı atlanır."""
        payload = {
            "model": model,
            "messages": messages,
            "stream": True,
            "think": False,
            "keep_alive": keep_alive,
            # num_ctx verilmezse Ollama küçük bir varsayılan kullanır ve belge
            # parçalarının bir kısmı sessizce kesilir.
            "options": {
                "num_predict": max_tokens,
                "temperature": 0.2,
                "num_ctx": int(os.getenv("OLLAMA_NUM_CTX") or 8192),
            },
        }
        with self.session.post(
            f"{self.base_url}/api/chat",
            json=payload,
            stream=True,
            timeout=self.timeout_seconds,
        ) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line:
                    continue
                data = json.loads(line)
                content = data.get("message", {}).get("content", "")
                if content:
                    yield content
                if data.get("done"):
                    break
