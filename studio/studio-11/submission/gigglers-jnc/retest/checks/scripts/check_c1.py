"""c1 check: do the OpenAI client's request schemas follow strict structured-output rules?

Usage: python check_c1.py <backend dir>   (run with a Python that has the backend's deps)
"""
import asyncio, json, os, sys, threading
from http.server import BaseHTTPRequestHandler, HTTPServer

backend = sys.argv[1]
sys.path.insert(0, backend)
captured = []


class H(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))) or b"{}")
        captured.append((self.path, body))
        msg = json.dumps({"error": {"message": "stand-in server", "type": "invalid_request_error"}}).encode()
        self.send_response(400); self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(msg))); self.end_headers(); self.wfile.write(msg)

    def log_message(self, *a):
        pass


srv = HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ["OPENAI_BASE_URL"] = f"http://127.0.0.1:{srv.server_port}/v1"
os.environ["OPENAI_API_KEY"] = "sk-test-not-a-real-key"

from rumor_mill import schemas  # noqa: E402
from rumor_mill.llm.base import LLMRequest, Message  # noqa: E402
from rumor_mill.llm.openai_client import OpenAIClient  # noqa: E402

MODELS = ["AgentStepOutput", "EvaluationOutput", "DebateMessage", "AdjudicatorOutput"]
role = list(schemas.AgentRole)[0]


def violations(schema, path="", root=True):
    out = []
    if not isinstance(schema, dict):
        return out
    if root and schema.get("type") != "object":
        out.append(f"{path or '/'}: root is not an object")
    for bad in ("default", "oneOf", "discriminator"):
        if bad in schema:
            out.append(f"{path}: has {bad}")
    if schema.get("type") == "object" or "properties" in schema:
        if schema.get("additionalProperties") is not False:
            out.append(f"{path}: additionalProperties is not false")
        props = set(schema.get("properties", {}))
        if props - set(schema.get("required", [])):
            out.append(f"{path}: not required: {sorted(props - set(schema.get('required', [])))}")
    for k in ("properties", "$defs", "definitions"):
        for name, sub in (schema.get(k) or {}).items():
            out += violations(sub, f"{path}/{k}/{name}", False)
    for k in ("items",):
        if isinstance(schema.get(k), dict):
            out += violations(schema[k], f"{path}/{k}", False)
    for k in ("anyOf", "allOf", "oneOf"):
        for i, sub in enumerate(schema.get(k) or []):
            out += violations(sub, f"{path}/{k}/{i}", False)
    return out


async def main():
    ok = True
    client = OpenAIClient()
    for name in MODELS:
        model = getattr(schemas, name)
        n = len(captured)
        req = LLMRequest(role, "inv_check", (Message("system", "check"), Message("user", "check")), model)
        try:
            await asyncio.wait_for(client.complete(req, model), timeout=120)
        except Exception as e:  # the stand-in always answers 400
            err = f"{type(e).__name__}: {str(e)[:160]}"
        else:
            err = "no error"
        sent = captured[n:]
        if not sent:
            print(f"FAIL {name}: no request reached the API (client raised {err})")
            ok = False
            continue
        path, body = sent[-1]
        fmt = (body.get("text") or {}).get("format") or {}
        if not fmt and "response_format" in body:
            rf = body["response_format"]; fmt = {"type": rf.get("type"), **(rf.get("json_schema") or {})}
        strict = fmt.get("strict") is True
        v = violations(fmt.get("schema") or {}) if strict else []
        if strict and v:
            ok = False
            print(f"FAIL {name}: {path} strict schema breaks {len(v)} rule(s): {v[:5]}")
        else:
            print(f"ok   {name}: {path} format={fmt.get('type')} strict={strict}")
    print("RESULT", "pass" if ok else "fail")


asyncio.run(main())
