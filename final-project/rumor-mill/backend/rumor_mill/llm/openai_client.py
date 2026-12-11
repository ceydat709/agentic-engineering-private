"""OpenAI client using structured outputs (strict JSON schema).

The model gets a strict-mode-compatible copy of each response schema; the
reply is then validated with the full Pydantic model (discriminators and all),
so a malformed reply raises ValidationError and the orchestrator's one repair
attempt handles it.

Reads OPENAI_API_KEY from the environment; the key is never put in a prompt.
"""

from __future__ import annotations

import copy
import json
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from ..schemas import Usage
from .base import InvalidOutput, LLMRequest, LLMResponse

T = TypeVar("T", bound=BaseModel)


def first_json_object(text: str) -> str:
    """The first complete JSON object in the reply. The model sometimes writes
    several steps back to back ('{"step":...}{"step":...}'); agents take one
    step per call, so only the first counts and the rest are ignored. It is
    still validated in full. Text that doesn't start with an object is
    returned as is, so validation reports the real problem."""
    text = text.strip()
    try:
        _, end = json.JSONDecoder().raw_decode(text)
    except json.JSONDecodeError:
        return text or "{}"
    return text[:end]


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Pydantic schema -> OpenAI strict mode: every property required,
    no additionalProperties, anyOf instead of oneOf, no defaults or
    discriminators, enum instead of const."""
    from openai.lib._pydantic import to_strict_json_schema

    schema = copy.deepcopy(to_strict_json_schema(model))

    def clean(o: Any) -> Any:
        if isinstance(o, dict):
            o.pop("default", None)
            o.pop("discriminator", None)
            if "oneOf" in o:
                o["anyOf"] = o.pop("oneOf")
            if "const" in o:
                o["enum"] = [o.pop("const")]
            if "properties" in o:
                o["required"] = list(o["properties"])
                o["additionalProperties"] = False
            for v in o.values():
                clean(v)
        elif isinstance(o, list):
            for v in o:
                clean(v)
        return o

    return clean(schema)


class OpenAIClient:
    def __init__(self, model: str = "gpt-5.6-luna", max_retries: int = 2, timeout: float = 120.0) -> None:
        from openai import AsyncOpenAI

        # Transport retries live here and only here (design: no other layer retries).
        self._client = AsyncOpenAI(max_retries=max_retries, timeout=timeout)
        self.model = model
        self.calls: list[LLMRequest] = []  # recorded inputs, for AC-7/AC-8 scans on real runs
        self._schemas: dict[type[BaseModel], dict[str, Any]] = {}

    def _format(self, model: type[BaseModel]) -> dict[str, Any]:
        if model not in self._schemas:
            self._schemas[model] = {"type": "json_schema", "name": model.__name__,
                                    "schema": strict_schema(model), "strict": True}
        return self._schemas[model]

    async def complete(self, request: LLMRequest, response_model: type[T]) -> LLMResponse[T]:
        self.calls.append(request)
        output_limit = getattr(self, "max_output_tokens", None)
        options = {"max_output_tokens": output_limit, "service_tier": "default", "store": False,
                   "reasoning": {"effort": "low"}} if output_limit is not None else {}
        resp = await self._client.responses.create(
            model=self.model,
            input=[{"role": m.role, "content": m.content} for m in request.messages],
            text={"format": self._format(response_model)},
            **options,
        )
        u = resp.usage
        usage = Usage(input_tokens=getattr(u, "input_tokens", 0) or 0,
                      output_tokens=getattr(u, "output_tokens", 0) or 0)
        try:
            parsed = response_model.model_validate_json(first_json_object(resp.output_text or ""))
        except ValidationError as e:  # refusal, empty or malformed -> the orchestrator's repair path
            raise InvalidOutput(e, usage) from e
        return LLMResponse(parsed=parsed, usage=usage)
