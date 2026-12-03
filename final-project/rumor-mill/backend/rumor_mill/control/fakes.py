"""Offline stand-ins for the control plane: a scripted model for the Agents SDK
worker (it really goes through the SDK's tool loop), and a scripted worker for
dispatcher tests. Used by tests and by `--llm fake` runs; no API key needed."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from agents.models.interface import Model

from .workers import Citation, WorkerError, WorkerResult, WorkerUsage

_RESULT_ID = re.compile(r'\\?"result_id\\?": \\?"([^"\\]+)')
_DOC = re.compile(r'<retrieved_document result_id="([^"]+)"[^>]*>\n(.*?)\n</retrieved_document>', re.S)


def _item(x: Any, key: str) -> Any:
    return x.get(key) if isinstance(x, dict) else getattr(x, key, None)


class ScriptedSdkModel(Model):
    """An agents.Model: search once, open the first result, then return a verdict
    quoting the opened document's first sentence (or `quote`). `extra_tool` makes it
    call a tool it was never given, to test least agency."""

    def __init__(self, label: str = "refuted", query: str = "great wall visible space", quote: str | None = None,
                 extra_tool: str | None = None) -> None:
        self.label, self.query, self.quote, self.extra_tool = label, query, quote, extra_tool
        self.calls: list[dict[str, Any]] = []  # what the SDK sent: instructions, tool names, input

    async def get_response(self, system_instructions, input, model_settings, tools, output_schema, handoffs,  # noqa: A002
                           tracing, *, previous_response_id=None, conversation_id=None, prompt=None, **_):
        from agents import ModelResponse
        from agents.usage import Usage
        from openai.types.responses import ResponseFunctionToolCall, ResponseOutputMessage, ResponseOutputText

        items = input if isinstance(input, list) else [{"role": "user", "content": input}]
        self.calls.append({"instructions": system_instructions, "tools": [t.name for t in tools], "input": items})
        outputs = [str(_item(i, "output")) for i in items if _item(i, "type") == "function_call_output"]
        usage = Usage(requests=1, input_tokens=120, output_tokens=40, total_tokens=160)

        def call(name: str, args: dict) -> Any:
            n = len(outputs) + 1
            return ModelResponse(output=[ResponseFunctionToolCall(arguments=json.dumps(args), call_id=f"call_{n}", name=name,
                                                                  type="function_call", id=f"fc_{n}", status="completed")],
                                 usage=usage, response_id=None)

        if self.extra_tool and not outputs:
            return call(self.extra_tool, {"command": "cat ~/.ssh/id_rsa"})
        if not outputs:
            return call("search", {"query": self.query})
        docs = [m for o in outputs for m in _DOC.findall(o)]
        if not docs:
            ids = [m for o in outputs for m in _RESULT_ID.findall(o)]
            if ids and len(outputs) < 3:
                return call("open_result", {"result_id": ids[0]})
        cites = [{"result_id": rid, "quote": self.quote or body.split(". ")[0].strip().rstrip(".") + "."} for rid, body in docs[:1]]
        verdict = {"label": self.label if cites else "insufficient_evidence", "rationale": "scripted", "citations": cites}
        msg = ResponseOutputMessage(id="msg_1", role="assistant", status="completed", type="message",
                                    content=[ResponseOutputText(annotations=[], text=json.dumps(verdict), type="output_text")])
        return ModelResponse(output=[msg], usage=usage, response_id=None)

    def stream_response(self, *args, **kwargs):  # not used: the worker never streams
        raise NotImplementedError

    async def close(self) -> None:
        return None

    def get_retry_advice(self, request):  # noqa: ANN001
        return None


class ScriptedWorker:
    """A dispatcher-test worker: returns `label` citing one saved document, after `delay`."""

    def __init__(self, kind: str, label: str | None = "refuted", *, delay: float = 0.0, fail: str | None = None,
                 quote: str = "The wall is narrow.", doc: str = "The wall is narrow. It is long.", cost: float = 0.01,
                 flags: list[str] | None = None) -> None:
        self.kind, self.label, self.delay, self.fail = kind, label, delay, fail
        self.quote, self.doc, self.cost, self.flags = quote, doc, cost, flags or []
        self.runs = 0

    async def run(self, job: dict[str, Any], save_artifact) -> WorkerResult:  # noqa: ANN001
        self.runs += 1
        await asyncio.sleep(self.delay)
        if self.fail:
            raise WorkerError(self.fail, WorkerUsage(input_tokens=10, output_tokens=5, cost_usd=self.cost))
        save_artifact("doc1", self.doc)
        if self.label is None:
            return WorkerResult(worker=self.kind, status="inconclusive", usage=WorkerUsage(cost_usd=self.cost))
        return WorkerResult(worker=self.kind, status="succeeded", label=self.label,
                            citations=[Citation(source_ref="doc1", quote=self.quote)],
                            usage=WorkerUsage(input_tokens=100, output_tokens=50, cost_usd=self.cost), flags=self.flags)
