"""Local multilingual Turkish vector embedder backed by llama-server (bge-m3 1024d)."""

from __future__ import annotations

import math
from collections.abc import Iterable

import httpx


def l2_normalize(vec: Iterable[float], expected_dim: int = 1024) -> list[float]:
    """Normalize vector to unit L2 length and validate expected dimensionality."""
    vals = [float(x) for x in vec]
    if len(vals) != expected_dim:
        raise ValueError(f"Beklenen vektor boyutu {expected_dim}, gelen {len(vals)}")
    norm = math.sqrt(sum(v * v for v in vals))
    if norm == 0.0:
        return vals
    return [v / norm for v in vals]


class LocalEmbedder:
    """Async client for local bge-m3 embedding endpoint."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8083/v1",
        model_name: str = "bge-m3",
        expected_dim: int = 1024,
        timeout_s: float = 15.0,
    ) -> None:
        self._endpoint = f"{base_url.rstrip('/')}/embeddings"
        self._model = model_name
        self._dim = expected_dim
        self._client = httpx.AsyncClient(timeout=timeout_s)

    async def close(self) -> None:
        await self._client.aclose()

    async def embed(self, text: str) -> list[float]:
        """Compute L2-normalized 1024d embedding for Turkish/English text."""
        clean = text.strip() or " "
        resp = await self._client.post(
            self._endpoint,
            json={"input": clean, "model": self._model},
        )
        resp.raise_for_status()
        payload = resp.json()
        raw = payload["data"][0]["embedding"]
        # Handle llama-server pooling shapes: list[float] or [[float, ...]]
        if raw and isinstance(raw[0], list):
            raw = raw[0]
        return l2_normalize(raw, expected_dim=self._dim)
