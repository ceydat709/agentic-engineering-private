"""The interface every model client implements (real OpenAI client, FakeLLM)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Generic, Literal, Protocol, TypeVar

from pydantic import BaseModel

from ..schemas import AgentRole, Usage

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class Message:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class LLMRequest:
    """One model call. Recorded by clients so tests can inspect exact inputs
    (AC-2 isolation, AC-7 injection, AC-8 leakage)."""

    agent: AgentRole
    investigation_id: str
    messages: tuple[Message, ...]
    response_model: type[BaseModel]

    def text(self) -> str:
        """Everything the model saw, as one string (for marker scans)."""
        return "\n".join(m.content for m in self.messages)


@dataclass(frozen=True)
class LLMResponse(Generic[T]):
    parsed: T
    usage: Usage = field(default_factory=Usage)


class InvalidOutput(Exception):
    """The model replied, but the reply doesn't validate. Carries the call's
    usage so the tokens still count toward the caps and the spend."""

    def __init__(self, error: Exception, usage: Usage) -> None:
        super().__init__(str(error))
        self.error = error
        self.usage = usage


class LLMClient(Protocol):
    async def complete(self, request: LLMRequest, response_model: type[T]) -> LLMResponse[T]:
        """Return one response that validates against response_model.

        Clients retry transport failures (up to 2, with backoff) but never
        retry invalid output: one repair attempt is the orchestrator's job.
        Raises InvalidOutput (with the call's usage) or pydantic.ValidationError
        if the output doesn't validate.
        """
        ...
