"""
Başlatıcının her açılışta çalıştırdığı hazırlık adımı:
  1. Yerel model seçiliyse Ollama'ya ulaşılıyor mu bakar, eksik modeli indirir.
  2. İndekslenmemiş belge varsa indeksler (arama modeli ilk seferde iner).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

import requests
from dotenv import load_dotenv

from src import llm_client


def ensure_ollama_model(model: str) -> None:
    """Model Ollama'da yoksa indirir. Ollama kapalıysa LLMConnectionError fırlatır."""
    base_url = (os.getenv("OLLAMA_BASE_URL") or "http://localhost:11434").rstrip("/")
    try:
        response = requests.get(f"{base_url}/api/tags", timeout=10)
        response.raise_for_status()
        installed = {item["name"] for item in response.json().get("models", [])}
        if model in installed or f"{model}:latest" in installed:
            return

        print(f"Model indiriliyor: {model} (boyutuna göre uzun sürebilir)")
        with requests.post(f"{base_url}/api/pull", json={"model": model}, stream=True, timeout=600) as pull:
            for line in pull.iter_lines():
                event = json.loads(line) if line else {}
                if "error" in event:
                    raise llm_client.LLMModelMissingError(event["error"])
                if event.get("total"):
                    done = event.get("completed", 0) / event["total"]
                    print(f"\r  %{done * 100:.0f}   ", end="", flush=True)
        print()
    except requests.RequestException as exc:
        raise llm_client.LLMConnectionError(str(exc)) from exc


def main() -> int:
    load_dotenv()
    if os.getenv("LLM_PROVIDER", "").strip().lower() == "ollama":
        try:
            ensure_ollama_model(llm_client.default_model())
        except llm_client.LLMConnectionError:
            print("Ollama'ya ulaşılamadı. Ollama'yı açın; kurulu değilse: https://ollama.com/download")
        except llm_client.LLMModelMissingError as exc:
            print(f"\nModel indirilemedi: {exc}")
    return subprocess.call([sys.executable, "-m", "src.ingest", "--missing"])


if __name__ == "__main__":
    sys.exit(main())
