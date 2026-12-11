"""L4 control plane: dispatches claims to two kinds of worker (the Rumor Mill
harness and a single agent in the OpenAI Agents SDK), owns their lifecycle,
keeps the cost ledger, verifies their results at fan-in, and escalates to a
person when the gate can't accept. See docs/CONTROL_PLANE.md."""

from .db import ControlStore, make_control_engine
from .gate import GateDecision, decide
from .plane import ControlPlane
from .workers import Citation, RumorMillWorker, WorkerError, WorkerResult, WorkerUsage

__all__ = ["Citation", "ControlPlane", "ControlStore", "GateDecision", "RumorMillWorker", "WorkerError",
           "WorkerResult", "WorkerUsage", "decide", "make_control_engine"]
