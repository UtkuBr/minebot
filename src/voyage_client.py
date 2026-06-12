from __future__ import annotations

import time
from typing import Literal

import voyageai


InputType = Literal["document", "query"]


class VoyageClient:
    """Voyage AI embedding API istemcisi."""

    def __init__(self, api_key: str, timeout_seconds: int = 60) -> None:
        if not api_key:
            raise ValueError("VOYAGE_API_KEY boş olamaz.")
        self._client = voyageai.Client(api_key=api_key)
        self.timeout_seconds = timeout_seconds

    def health_check(self) -> None:
        """API erişilebilirliğini test eder; başarısız olursa hata fırlatır."""
        self._client.embed(
            texts=["ping"],
            model="voyage-3",
            input_type="query",
        )

    def embed(
        self,
        model: str,
        texts: list[str],
        input_type: InputType = "document",
        max_retries: int = 3,
    ) -> list[list[float]]:
        if not texts:
            return []

        last_exc: Exception | None = None
        for attempt in range(max_retries):
            try:
                result = self._client.embed(
                    texts=texts,
                    model=model,
                    input_type=input_type,
                    truncation=True,
                )
                return result.embeddings
            except Exception as exc:
                last_exc = exc
                if attempt == max_retries - 1:
                    break
                time.sleep(2 ** attempt)

        raise RuntimeError(f"Voyage embed çağrısı başarısız oldu: {last_exc}")


_default_client: VoyageClient | None = None


def get_voyage_client(api_key: str, timeout_seconds: int = 60) -> VoyageClient:
    global _default_client
    if _default_client is None:
        _default_client = VoyageClient(api_key=api_key, timeout_seconds=timeout_seconds)
    return _default_client
