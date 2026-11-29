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
