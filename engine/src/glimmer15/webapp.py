#!/usr/bin/env python3
"""Strata web console: chat UI, skills, live status monitor and OpenAI API.

Serves the single-page console at /, a streaming chat API at /api/chat
(with native tool-call/skill execution), GPU+engine monitoring at /api/status,
and OpenAI-compatible endpoints under /v1.
"""
import argparse
import ast
import datetime
import json
import math
import operator
import os
import re
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from glimmer_serve import Runner, MODEL, EFFORTS  # noqa: E402

HERE_HTML = (HERE / "webui.html").read_text(encoding="utf-8")

RUN_LOCK = threading.Lock()
ENGINE = {
    "runner": None,
    "loading": True,
    "started": None,
    "requests": 0,
    "busy": False,
    "last": None,
    "model_dir": None,
}

# ---------------------------------------------------------------- skills ----

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod, ast.Pow: operator.pow,
        ast.USub: operator.neg, ast.UAdd: operator.pos}
_FUNCS = {"sqrt": math.sqrt, "abs": abs, "min": min, "max": max,
          "log": math.log, "log10": math.log10, "exp": math.exp,
          "round": round, "sin": math.sin, "cos": math.cos, "tan": math.tan}


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id in _FUNCS and not node.keywords):
        return _FUNCS[node.func.id](*[_eval(a) for a in node.args])
    raise ValueError("unsupported expression element")


def gpu_stats():
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.used,memory.total,"
             "utilization.gpu,temperature.gpu", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10)
        gpus = []
        for line in out.stdout.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 5:
                gpus.append({"name": parts[0], "mem_used_mib": int(parts[1]),
                             "mem_total_mib": int(parts[2]),
                             "util_percent": int(parts[3]),
                             "temp_c": int(parts[4])})
        return gpus
    except Exception:
        return []


def skill_get_current_time(_args):
    now = datetime.datetime.now().astimezone()
    return {"iso": now.isoformat(), "local": now.strftime("%Y-%m-%d %H:%M:%S %Z"),
            "utc": datetime.datetime.now(datetime.timezone.utc).isoformat()}


def skill_calculate(args):
    expr = str(args.get("expression", ""))
    if len(expr) > 500:
        raise ValueError("expression too long")
    try:
        value = _eval(ast.parse(expr, mode="eval"))
    except (ValueError, OverflowError, ZeroDivisionError, TypeError) as exc:
        raise ValueError(f"cannot evaluate {expr!r}: {exc}") from exc
    return {"expression": expr, "result": value}


def skill_system_status(_args):
    info = {"gpus": gpu_stats(),
            "python": sys.version.split()[0],
            "platform": sys.platform,
            "uptime_s": round(time.time() - ENGINE["started"], 1) if ENGINE["started"] else None}
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory"],
            capture_output=True, text=True, timeout=15)
        info["free_ram_mib"] = int(out.stdout.strip()) // 1024
    except Exception:
        pass
    return info


SKILLS = {
    "get_current_time": (skill_get_current_time,
        "Get the current local and UTC date and time."),
    "calculate": (skill_calculate,
        "Evaluate an arithmetic expression, e.g. '(37+19)*3', 'sqrt(144)'."),
    "system_status": (skill_system_status,
        "GPU utilization, VRAM usage, temperature and system uptime."),
}


def skill_tools():
    defs = []
    for name, (_, desc) in SKILLS.items():
        defs.append({"type": "function", "function": {
            "name": name, "description": desc,
            "parameters": {"type": "object", "properties": {}, "required": []}
            if name != "calculate" else {
                "type": "object",
                "properties": {"expression": {
                    "type": "string",
                    "description": "Arithmetic expression using + - * / // % ** sqrt abs min max log exp"}},
                "required": ["expression"]}}})
    return defs


def execute_skill(name, args):
    if name not in SKILLS:
        return {"error": f"unknown skill {name}"}
    handler, _ = SKILLS[name]
    try:
        return handler(args if isinstance(args, dict) else {})
    except Exception as exc:
        return {"error": str(exc)}

# ------------------------------------------------------------- completion --


class Collector:
    """Reassemble an OpenAI streaming response from chunk deltas."""

    def __init__(self):
        self.content = ""
        self.reasoning = ""
        self.calls = {}
        self.finish = None
        self.usage = None
        self.timings = None

    def chunk(self, ch):
        for c in ch.get("choices", []):
            delta = c.get("delta") or {}
            if delta.get("content"):
                self.content += delta["content"]
            if delta.get("reasoning_content"):
                self.reasoning += delta["reasoning_content"]
            for tc in delta.get("tool_calls") or []:
                self.calls[tc.get("index", len(self.calls))] = tc
            if c.get("finish_reason"):
                self.finish = c["finish_reason"]
        if ch.get("usage"):
            self.usage = ch["usage"]
        if ch.get("timings"):
            self.timings = ch["timings"]

    def message(self):
        msg = {"role": "assistant", "content": self.content or None}
        if self.reasoning:
            msg["reasoning_content"] = self.reasoning
        if self.calls:
            msg["tool_calls"] = [self.calls[k] for k in sorted(self.calls)]
        return msg


def stream_complete(request, on_chunk):
    """Run one streaming completion; on_chunk receives raw OpenAI chunks."""
    runner = ENGINE["runner"]
    request = dict(request)
    request["stream"] = True
    request.setdefault("include_usage", True)
    request.setdefault("max_tokens", ENGINE["max_tokens"])
    with RUN_LOCK:
        ENGINE["busy"] = True
        try:
            runner.complete(request, send=on_chunk)
        finally:
            ENGINE["busy"] = False
            ENGINE["requests"] += 1
            ENGINE["last"] = {"at": time.time()}


def agent_chat(messages, effort, max_tokens, use_skills, on_chunk,
               max_rounds=6):
    """Chat loop with skill (tool) execution. Returns final metadata."""
    history_msgs = list(messages)
    tools = skill_tools() if use_skills else []
    usage = None
    timings = None
    rounds = 0
    for _ in range(max_rounds):
        rounds += 1
        req = {"messages": history_msgs, "max_tokens": max_tokens,
               "reasoning_effort": effort}
        if tools:
            req["tools"] = tools
        col = Collector()

        def sink(ch):
            col.chunk(ch)
            on_chunk(ch)

        stream_complete(req, sink)
        msg = col.message()
        if msg.get("tool_calls"):
            entry = {"role": "assistant", "content": msg.get("content")}
            if msg.get("reasoning_content"):
                entry["reasoning_content"] = msg["reasoning_content"]
            entry["tool_calls"] = msg["tool_calls"]
            history_msgs.append(entry)
            for tc in msg["tool_calls"]:
                name = tc["function"]["name"]
                raw = tc["function"].get("arguments") or "{}"
                try:
                    args = json.loads(raw) if isinstance(raw, str) else raw
                except ValueError:
                    args = {}
                on_chunk({"__skill_call__": {"name": name, "arguments": args,
                                             "id": tc.get("id")}})
                result = execute_skill(name, args)
                on_chunk({"__skill_result__": {"name": name, "result": result}})
                history_msgs.append({"role": "tool", "name": name,
                                     "tool_call_id": tc["id"],
                                     "content": json.dumps(result, ensure_ascii=False)})
            usage, timings = col.usage, col.timings
            continue
        usage, timings = col.usage, col.timings
        break
    return {"usage": usage, "timings": timings, "rounds": rounds}

# ------------------------------------------------------------------ HTTP ---


class Handler(BaseHTTPRequestHandler):
    server_version = "StrataConsole/1.0"

    def log_message(self, fmt, *args):
        pass

    def _send(self, status, body, ctype="application/json"):
        data = body.encode("utf-8") if isinstance(body, str) else json.dumps(
            body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _json_body(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            return json.loads(raw)
        except ValueError:
            return None

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/" or path == "/index.html":
            return self._send(200, HERE_HTML, "text/html")
        if path == "/health":
            runner = ENGINE["runner"]
            return self._send(200, {"ok": runner is not None
                                    and runner.proc.poll() is None,
                                    "loading": ENGINE["loading"]})
        if path == "/api/status":
            return self._send(200, self.status())
        if path == "/api/skills":
            return self._send(200, {"skills": [
                {"name": name, "description": desc} for name, (_, desc) in SKILLS.items()]})
        if path == "/v1/models":
            return self._send(200, {"object": "list", "data": [{
                "id": MODEL, "object": "model",
                "created": int(ENGINE["started"] or time.time()),
                "owned_by": "strata-glimmer"}]})
        return self._send(404, {"error": {"message": "not found"}})

    def status(self):
        runner = ENGINE["runner"]
        engine = ("loading" if ENGINE["loading"]
                  else "running" if runner is not None and runner.proc.poll() is None
                  else "stopped")
        last = ENGINE["last"]
        return {
            "engine": engine,
            "busy": ENGINE["busy"],
            "model": MODEL,
            "model_dir": str(ENGINE["model_dir"]) if ENGINE["model_dir"] else None,
            "uptime_s": round(time.time() - ENGINE["started"], 1) if ENGINE["started"] else 0,
            "requests": ENGINE["requests"],
            "gpus": gpu_stats(),
            "last_request_at": last["at"] if last else None,
        }

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/chat":
            return self.api_chat()
        if path == "/v1/chat/completions":
            return self.v1_chat()
        return self._send(404, {"error": {"message": "not found"}})

    def _sse_open(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()

    def api_chat(self):
        body = self._json_body()
        if body is None or not isinstance(body.get("messages"), list):
            return self._send(400, {"error": {"message": "expected {messages:[...], effort?, max_tokens?, skills?}"}})
        messages = body["messages"]
        effort = body.get("effort") or ENGINE["effort"]
        if effort not in EFFORTS:
            effort = ENGINE["effort"]
        max_tokens = int(body.get("max_tokens") or ENGINE["max_tokens"])
        use_skills = bool(body.get("skills", True))
        self._sse_open()

        def emit(event, data):
            self.wfile.write(("event: %s\ndata: %s\n\n" % (
                event, json.dumps(data, ensure_ascii=False))).encode("utf-8"))
            self.wfile.flush()

        def on_chunk(ch):
            if "__skill_call__" in ch:
                return emit("tool_call", ch["__skill_call__"])
            if "__skill_result__" in ch:
                return emit("tool_result", ch["__skill_result__"])
            for c in ch.get("choices", []):
                delta = c.get("delta") or {}
                piece = {}
                if delta.get("content"):
                    piece["content"] = delta["content"]
                if delta.get("reasoning_content"):
                    piece["reasoning"] = delta["reasoning_content"]
                if piece:
                    emit("delta", piece)
                if c.get("finish_reason"):
                    emit("finish", {"finish_reason": c["finish_reason"]})

        try:
            result = agent_chat(messages, effort, max_tokens, use_skills, on_chunk)
            emit("done", {"usage": result["usage"], "timings": result["timings"],
                          "rounds": result["rounds"]})
        except ValueError as exc:
            emit("error", {"message": str(exc)})
        except Exception as exc:
            emit("error", {"message": f"internal error: {exc}"})

    def v1_chat(self):
        body = self._json_body()
        if body is None:
            return self._send(400, {"error": {"message": "expected JSON body"}})
        messages = body.get("messages")
        if not isinstance(messages, list):
            return self._send(400, {"error": {"message": "expected messages array"}})
        req = {k: body[k] for k in
               ("messages", "tools", "tool_choice", "parallel_tool_calls",
                "temperature", "top_p", "top_k", "min_p", "seed", "stop",
                "max_tokens", "max_completion_tokens", "reasoning_effort",
                "enable_thinking", "prefix_cache")
               if body.get(k) is not None}
        req.setdefault("max_tokens", ENGINE["max_tokens"])
        req.setdefault("reasoning_effort", ENGINE["effort"])
        stream = bool(body.get("stream", False))
        try:
            if stream:
                self._sse_open()

                def on_chunk(ch):
                    self.wfile.write(("data: %s\n\n" %
                                      json.dumps(ch, ensure_ascii=False)).encode("utf-8"))
                    self.wfile.flush()

                stream_complete(req, on_chunk)
                self.wfile.write(b"data: [DONE]\n\n")
                self.wfile.flush()
                return
            col = Collector()
            stream_complete(req, col.chunk)
            msg = col.message()
            self._send(200, {
                "id": "chatcmpl-" + uuid.uuid4().hex,
                "object": "chat.completion",
                "created": int(time.time()),
                "model": MODEL,
                "choices": [{"index": 0, "message": msg,
                             "finish_reason": col.finish or "stop"}],
                "usage": col.usage or {},
            })
        except ValueError as exc:
            return self._send(400, {"error": {"message": str(exc)}})
        except Exception as exc:
            return self._send(500, {"error": {"message": f"internal error: {exc}"}})

# ------------------------------------------------------------------ main ---


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", required=True, type=Path)
    parser.add_argument("--runner", type=Path)
    parser.add_argument("--gpus", type=int, choices=(1, 2, 4), default=1)
    parser.add_argument("--capacity", type=int, default=12288)
    parser.add_argument("--max-tokens", type=int, default=2048)
    parser.add_argument("--reasoning-effort", choices=EFFORTS, default="low")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18000)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    ENGINE["model_dir"] = args.model_dir
    ENGINE["max_tokens"] = args.max_tokens
    ENGINE["effort"] = args.reasoning_effort
    ENGINE["started"] = time.time()

    runner_path = args.runner or (HERE / "build" / "glimmer_runner.exe")
    run_args = argparse.Namespace(
        model_dir=args.model_dir, runner=runner_path, gpus=args.gpus,
        capacity=args.capacity, cvec=None, cvec_scale=None, cvec_layers=None,
        max_tokens=args.max_tokens, reasoning_effort=args.reasoning_effort)

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://{args.host}:{args.port}/"
    print(f"Console listening on {url} (engine loading...)", flush=True)

    ENGINE["runner"] = Runner(run_args)
    ENGINE["loading"] = False
    print(f"Engine ready. Console: {url}", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if ENGINE["runner"]:
            ENGINE["runner"].close()


if __name__ == "__main__":
    main()