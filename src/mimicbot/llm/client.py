"""The only module that talks to the LLM provider. Any OpenAI-compatible endpoint works
(Gemini, DeepSeek, OpenAI, Groq, OpenRouter…): switch with LLM_BASE_URL / LLM_API_KEY / LLM_MODEL."""

import asyncio

import openai
from openai import AsyncOpenAI

REQUEST_TIMEOUT = 30.0  # seconds, for the whole call including SDK retries


class LLMError(Exception):
    """Any failure talking to the LLM (network, 4xx/5xx, 429 rate limit, timeout)."""


class LLMClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        max_tokens: int = 1024,
        temperature: float = 0.9,
        client: AsyncOpenAI | None = None,
        reasoning_effort: str | None = None,
    ) -> None:
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.reasoning_effort = reasoning_effort
        # An empty key would make the SDK fall back to OPENAI_API_KEY; send a dummy instead
        # so a missing key shows up as a clear 401 in the logs.
        self._client = client or AsyncOpenAI(
            base_url=base_url, api_key=api_key or "unset", timeout=REQUEST_TIMEOUT
        )

    async def complete(self, messages: list[dict[str, str]]) -> str:
        """Return the reply text, or "" when the model returned nothing (e.g. a thinking
        model spent all tokens on reasoning). Raises LLMError on any failure."""
        extra = {"reasoning_effort": self.reasoning_effort} if self.reasoning_effort else {}
        try:
            response = await asyncio.wait_for(
                self._client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    max_tokens=self.max_tokens,
                    temperature=self.temperature,
                    **extra,
                ),
                timeout=REQUEST_TIMEOUT,
            )
        except (openai.OpenAIError, TimeoutError) as exc:
            raise LLMError(f"{type(exc).__name__}: {exc}") from exc
        choices = getattr(response, "choices", None) or []
        if not choices:
            return ""
        return choices[0].message.content or ""
