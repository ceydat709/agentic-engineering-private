"""A scriptable fake model client for tests and offline development.

Script responses per agent role, as a list consumed in order. Each item is
either a ready response (a pydantic model instance) or a function that takes
the LLMRequest and returns one, so a fake can react to what it was sent:

    fake = FakeLLM({
        AgentRole.RESEARCH: [AgentStepOutput(step=SearchStep(query="eiffel tower 1889")), ...],
        AgentRole.SKEPTIC: always(lambda req: AgentStepOutput(step=SearchStep(query="more"))),
    })

Every request is recorded in fake.calls for assertions on model inputs.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from itertools import repeat
from typing import TypeVar, Union

from pydantic import BaseModel

from ..schemas import AgentRole, Usage
from .base import LLMRequest, LLMResponse

T = TypeVar("T", bound=BaseModel)
Scripted = Union[BaseModel, Callable[[LLMRequest], BaseModel]]


class FakeLLMExhausted(AssertionError):
    pass


def always(item: Scripted) -> Iterator[Scripted]:
    """Repeat one response forever, e.g. an agent that always asks for more work."""
    return repeat(item)


class FakeLLM:
    def __init__(
        self,
        script: dict[AgentRole, list[Scripted] | Iterator[Scripted]] | None = None,
        usage_per_call: Usage | None = None,
    ) -> None:
        self._script = {role: iter(items) for role, items in (script or {}).items()}
        self.usage_per_call = usage_per_call or Usage(input_tokens=100, output_tokens=50)
        self.calls: list[LLMRequest] = []

    def calls_for(self, agent: AgentRole) -> list[LLMRequest]:
        return [c for c in self.calls if c.agent == agent]

    async def complete(self, request: LLMRequest, response_model: type[T]) -> LLMResponse[T]:
        self.calls.append(request)
        try:
            item = next(self._script[request.agent])
        except (KeyError, StopIteration):
            raise FakeLLMExhausted(f"no scripted response left for {request.agent}") from None
        value = item(request) if callable(item) and not isinstance(item, BaseModel) else item
        # Validate like a real client would: a script can return invalid output
        # (e.g. a dict) to exercise the orchestrator's repair path.
        parsed = response_model.model_validate(
            value.model_dump() if isinstance(value, BaseModel) else value
        )
        return LLMResponse(parsed=parsed, usage=self.usage_per_call)
