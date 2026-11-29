"""OpenAI client using structured outputs.

NOT YET RUN against the real API: the course requires the team to confirm the
model provider before any real call. The first smoke test will exercise it.
Reads OPENAI_API_KEY from the environment; the key is never put in a prompt.
"""

from __future__ import annotations

import asyncio
from typing import TypeVar

from pydantic import BaseModel

from ..schemas import Usage
from .base import LLMRequest, LLMResponse

T = TypeVar("T", bound=BaseModel)


class OpenAIClient:
    def __init__(self, model: str = "gpt-5.6-luna", max_retries: int = 2, timeout: float = 60.0) -> None:
        from openai import AsyncOpenAI

        # Transport retries live here and only here (design: no other layer retries).
        self._client = AsyncOpenAI(max_retries=max_retries, timeout=timeout)
        self.model = model
        self.calls: list[LLMRequest] = []  # recorded inputs, for AC-7/AC-8 scans on real runs

    async def complete(self, request: LLMRequest, response_model: type[T]) -> LLMResponse[T]:
        self.calls.append(request)
        resp = await self._client.responses.parse(
            model=self.model,
            input=[{"role": m.role, "content": m.content} for m in request.messages],
            text_format=response_model,
        )
        parsed = resp.output_parsed
        if parsed is None:
            # Refusal or empty output: surface as invalid output so the
            # orchestrator's single repair attempt handles it.
            response_model.model_validate({})  # raises ValidationError
        usage = Usage(
            input_tokens=getattr(resp.usage, "input_tokens", 0) or 0,
            output_tokens=getattr(resp.usage, "output_tokens", 0) or 0,
        )
        return LLMResponse(parsed=parsed, usage=usage)


_ = asyncio
