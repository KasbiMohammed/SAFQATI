"""AI provider protocol + factory.

Capabilities: embeddings, chat completions (JSON-mode analysis), document
extraction orchestration stays in services; this layer only talks to the model.
"""

import json
from typing import Protocol

from app.core.config import get_settings


class AiProvider(Protocol):
    name: str

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one embedding vector per input text."""
        ...

    def chat_json(self, system: str, user: str, *, max_tokens: int = 4000) -> dict:
        """Return a parsed JSON object from the model."""
        ...

    def estimate_cost_usd(self, *, prompt_tokens: int = 0, completion_tokens: int = 0) -> float:
        ...


class FakeAiAdapter:
    """Deterministic offline adapter for tests/dev.

    NOT a real AI: returns rule-based placeholders so the pipeline can be
    exercised end-to-end. Analyses produced through it are marked provider='fake'
    and must never be presented as real AI output.
    """

    name = "fake"

    def embed(self, texts: list[str]) -> list[list[float]]:
        # Deterministic bag-of-words-ish hashing into 64 dims
        import hashlib
        import math

        vecs = []
        for text in texts:
            vec = [0.0] * 64
            for token in text.lower().split():
                h = int(hashlib.md5(token.encode()).hexdigest(), 16)
                vec[h % 64] += 1.0
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vecs.append([v / norm for v in vec])
        return vecs

    def chat_json(self, system: str, user: str, *, max_tokens: int = 4000) -> dict:
        # Echo back a minimal valid structure; tests assert pipeline mechanics,
        # not AI quality.
        return {
            "summary": "[FAKE ADAPTER] Analyse simulée - fournisseur IA non connecté.",
            "requirements": [],
            "deadlines": [],
            "amounts": [],
            "warnings": ["fake_adapter_output"],
            "citations": [],
        }

    def estimate_cost_usd(self, *, prompt_tokens: int = 0, completion_tokens: int = 0) -> float:
        return 0.0


class OpenAiAdapter:
    """OpenAI / Azure OpenAI adapter (decision ADR-002).

    Requires OPENAI_API_KEY. For Azure, set OPENAI_BASE_URL to the Azure
    endpoint and OPENAI_MODEL to the deployment name.
    """

    name = "openai"

    # Approximate USD pricing per 1M tokens (gpt-4o-mini class); update when model changes
    _PRICES = {
        "gpt-4o-mini": {"prompt": 0.15, "completion": 0.60},
        "gpt-4o": {"prompt": 2.50, "completion": 10.00},
    }

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is not configured")
        from openai import OpenAI

        kwargs = {"api_key": settings.openai_api_key}
        base_url = getattr(settings, "openai_base_url", "") or ""
        if base_url:
            kwargs["base_url"] = base_url
        self._client = OpenAI(**kwargs)
        self._model = settings.openai_model
        self._embedding_model = settings.openai_embedding_model

    def embed(self, texts: list[str]) -> list[list[float]]:
        resp = self._client.embeddings.create(model=self._embedding_model, input=texts)
        return [d.embedding for d in resp.data]

    def chat_json(self, system: str, user: str, *, max_tokens: int = 4000) -> dict:
        resp = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            response_format={"type": "json_object"},
            max_tokens=max_tokens,
            temperature=0,
        )
        content = resp.choices[0].message.content or "{}"
        return json.loads(content)

    def estimate_cost_usd(self, *, prompt_tokens: int = 0, completion_tokens: int = 0) -> float:
        price = self._PRICES.get(self._model, self._PRICES["gpt-4o-mini"])
        return (prompt_tokens * price["prompt"] + completion_tokens * price["completion"]) / 1_000_000


def get_ai_provider() -> AiProvider:
    """Factory: AI_PROVIDER env selects the adapter.

    - 'fake' (or missing key with provider=openai in dev) -> FakeAiAdapter,
      explicitly labeled; never presented as real AI output.
    - 'openai' with key -> OpenAiAdapter.
    """
    settings = get_settings()
    provider = settings.ai_provider.lower()

    if provider == "openai" and settings.openai_api_key:
        return OpenAiAdapter()
    if provider == "openai":
        # Dev fallback: keep pipeline usable without a key, clearly flagged.
        return FakeAiAdapter()
    return FakeAiAdapter()
