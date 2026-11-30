"""Offline: every response model converts to an OpenAI strict-mode schema,
and a strict-shaped reply still validates with the full Pydantic model."""

from __future__ import annotations

import pytest

from rumor_mill.llm.openai_client import strict_schema
from rumor_mill.schemas import AdjudicatorOutput, AgentStepOutput, ClaimExtraction, DebateMessage, EvaluationOutput

MODELS = [AgentStepOutput, EvaluationOutput, DebateMessage, AdjudicatorOutput, ClaimExtraction]
BANNED = {"oneOf", "discriminator", "default", "const", "allOf"}


def _walk(o, path=""):
    if isinstance(o, dict):
        yield path, o
        for k, v in o.items():
            yield from _walk(v, f"{path}/{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from _walk(v, f"{path}[{i}]")


@pytest.mark.parametrize("model", MODELS)
def test_strict_schema(model):
    for path, node in _walk(strict_schema(model)):
        assert not (BANNED & set(node)), f"{model.__name__}{path}: {BANNED & set(node)}"
        if "properties" in node:
            assert set(node["required"]) == set(node["properties"]), path
            assert node["additionalProperties"] is False, path


def test_strict_shaped_replies_validate():
    # Strict mode makes every field required, so optional fields arrive as null.
    step = AgentStepOutput.model_validate_json(
        '{"step": {"action": "finish", "result": {"evidence": [{"source_id": "src_1", "quote": "q",'
        ' "location": {"page_id": null, "sentence_id": null, "char_start": null, "char_end": null},'
        ' "stance": "refutes", "note": null}], "position": {"label": "refuted", "rationale": "r",'
        ' "evidence_ids": []}, "open_questions": []}}}')
    assert step.step.action == "finish"
    adj = AdjudicatorOutput.model_validate_json(
        '{"output": {"decision": "recheck", "recheck": {"queries": ["a"], "reason": "b"}}}')
    assert adj.output.decision == "recheck"


# --- Found in the Nov 29 smoke test: the model sometimes writes several steps
# back to back, and calls with invalid replies didn't count toward spend.

import asyncio
from types import SimpleNamespace

from rumor_mill.llm import InvalidOutput
from rumor_mill.llm.openai_client import OpenAIClient, first_json_object


def test_first_json_object_takes_one_step():
    two = '{"step":{"action":"search","query":"a"}}{"step":{"action":"open","result_id":"r1"}}'
    assert first_json_object(two) == '{"step":{"action":"search","query":"a"}}'
    assert first_json_object('  {"a": "}{"}\n') == '{"a": "}{"}'  # braces inside strings
    assert first_json_object("") == "{}"
    assert first_json_object("not json") == "not json"


def _client(output_text: str) -> OpenAIClient:
    c = OpenAIClient.__new__(OpenAIClient)
    c.model, c.calls, c._schemas = "m", [], {}

    async def create(**_):
        return SimpleNamespace(output_text=output_text, usage=SimpleNamespace(input_tokens=100, output_tokens=7))

    c._client = SimpleNamespace(responses=SimpleNamespace(create=create))
    return c


def _req():
    from rumor_mill.llm import LLMRequest, Message
    from rumor_mill.schemas import AgentRole
    return LLMRequest(AgentRole.SINGLE, "inv", (Message("user", "x"),), AgentStepOutput)


def test_back_to_back_steps_parse_as_the_first():
    c = _client('{"step":{"action":"search","query":"a"}}{"step":{"action":"search","query":"b"}}')
    resp = asyncio.run(c.complete(_req(), AgentStepOutput))
    assert resp.parsed.step.query == "a" and resp.usage.input_tokens == 100


def test_invalid_reply_carries_its_usage():
    c = _client('{"step":{"action":"fly"}}')
    with pytest.raises(InvalidOutput) as info:
        asyncio.run(c.complete(_req(), AgentStepOutput))
    assert info.value.usage.input_tokens == 100 and info.value.usage.output_tokens == 7
