from __future__ import annotations

import json

import requests


class OllamaClient:
    """Ollama REST API istemcisi."""

    def __init__(self, base_url: str, timeout_seconds: int = 180) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.session = requests.Session()

    def list_models(self) -> dict:
        """Ollama'nın erişilebilir olup olmadığını test etmek için kullanılabilir."""
        response = self.session.get(
            f"{self.base_url}/api/tags",
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        return response.json()

    def embed(
        self,
        model: str,
        texts: list[str],
        keep_alive: str = "10m",
    ) -> list[list[float]]:
        """
        Metin listesini embedding vektörlerine çevirir.
        Ollama /api/embed endpoint'i tek metin veya metin listesi kabul eder.
        """
        if not texts:
            return []

        payload = {
            "model": model,
            "input": texts,
            "truncate": True,
            "keep_alive": keep_alive,
        }

        response = self.session.post(
            f"{self.base_url}/api/embed",
            json=payload,
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()

        data = response.json()
        embeddings = data.get("embeddings", [])

        if not embeddings:
            raise RuntimeError("Ollama embedding yanıtı boş döndü.")

        return embeddings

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
            "options": {"num_predict": max_tokens, "temperature": 0.2},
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


# ──────────────────────────────────────────────
# Singleton Factory
# ──────────────────────────────────────────────

_default_client: OllamaClient | None = None


def get_ollama_client(base_url: str, timeout_seconds: int = 180) -> OllamaClient:
    """Aynı parametrelerle tekrar tekrar client oluşturmayı önler."""
    global _default_client
    if _default_client is None or _default_client.base_url != base_url.rstrip("/"):
        _default_client = OllamaClient(base_url=base_url, timeout_seconds=timeout_seconds)
    return _default_client