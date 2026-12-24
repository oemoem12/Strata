#!/usr/bin/env python3
"""Chat with a packed INT4 or GGUF target, image encoder and DFlash-2 assistant."""
import argparse
import hmac
import json
import os
import re
import signal
import subprocess
import sys
import threading
import traceback
import time
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from jinja2.sandbox import ImmutableSandboxedEnvironment
from tokenizers import Tokenizer
from tokenizers.decoders import DecodeStream

from glimmer_protocol import Channels, Policy, fail, history

MODEL = "muse-glimmer"
EFFORTS = ("off", "low", "medium", "high", "xhigh")
EFFORT_ALIASES = {"none": "off", "max": "xhigh", "x-high": "xhigh", "highest": "xhigh"}


def normalize_effort(value):
    key = value.strip().lower() if isinstance(value, str) else value
    key = EFFORT_ALIASES.get(key, key)
    if key not in EFFORTS:
        fail("unsupported reasoning_effort")
    return key


class Telemetry:
    """Live engine readings for Strata's monitor, in the shape its dashboard expects.

    The host polls /metrics every second while the Monitor is open. Everything here is
    measured from the runner's own timings and token counts; nothing is invented. The
    lock lets the poll read a consistent snapshot while a completion updates it.
    """

    MAX_REQUESTS = 200
    MAX_HISTORY = 60

    def __init__(self, capacity):
        self.lock = threading.Lock()
        self.capacity = capacity
        self.state = "idle"
        self.prompt_read = 0
        self.prompt_total = 0
        self.generated = 0
        self.max_tokens = 0
        self.tok_s = 0.0
        self.prefill_tok_s_mean = 0.0
        self.running = 0
        self.queued = 0
        self.requests = []
        self.totals = dict(requests=0, prompt_tokens=0, output_tokens=0, reused=0,
                           prompt_ms=0, decode_ms=0, since=time.time())
        self.history = {"tok_s": [], "prefill_tok_s_mean": [], "gpu_util": [],
                        "cpu": [], "ram_used": [], "gpu_mem_used": []}
        self._decode_start = 0.0

    def begin(self, prompt_tokens, max_tokens):
        with self.lock:
            # The runner spends its first phase reading the prompt before it
            # emits any token. Call that reading, so the Monitor does not
            # show a generating request with no speed while prefill runs.
            self.state = "reading"
            self.prompt_read = 0
            self.prompt_total = prompt_tokens
            self.generated = 0
            self.max_tokens = max_tokens
            self.tok_s = 0.0
            self.prefill_tok_s_mean = 0.0
            self.running = 1
            self._decode_start = 0.0

    def prefill(self, done, total, elapsed):
        """Live prompt-reading progress from the runner's prefill chunks."""
        with self.lock:
            self.state = "reading"
            self.prompt_read = max(0, min(int(done), int(total)))
            self.prompt_total = max(0, int(total))
            if self.prompt_read and elapsed and elapsed > 0.05:
                self.prefill_tok_s_mean = self.prompt_read / elapsed

    def abort(self):
        """A failed request leaves the live state idle without erasing the last speeds."""
        with self.lock:
            self.state = "idle"
            self.prompt_read = 0
            self.prompt_total = 0
            self.generated = 0
            self.max_tokens = 0
            self.running = 0
            self._decode_start = 0.0

    def progress(self, generated):
        """Update the live decode speed from emitted tokens. The runner emits in batches, so the
        first batch starts the clock; the reading refines with each batch instead of jumping only
        at the end of the request."""
        with self.lock:
            now = time.monotonic()
            if not self._decode_start:
                self._decode_start = now
            self.generated = generated
            self.prompt_read = self.prompt_total
            elapsed = now - self._decode_start
            if elapsed > 0.05:
                self.tok_s = generated / elapsed
            self.state = "generating"

    def finish(self, row, usage, finish_reason):
        """Record one finished request from the runner's own timings and usage."""
        with self.lock:
            prompt_tokens = usage.get("prompt_tokens") or 0
            output_tokens = usage.get("completion_tokens") or 0
            reused = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
            pp_s = float(row.get("pp_s") or 0)
            seconds = float(row.get("seconds") or 0)
            wall_s = float(row.get("wall_s") or seconds)
            prompt_ms = pp_s * 1000
            decode_ms = seconds * 1000
            tok_s = float(row.get("tok_s") or 0)
            prefill_tps = prompt_tokens / pp_s if pp_s > 0 else 0.0
            self.requests.insert(0, dict(
                id=row.get("id"), time=time.time(), prompt_tokens=prompt_tokens,
                output_tokens=output_tokens, reused=reused, decode_tok_s=tok_s,
                prompt_ms=prompt_ms, hit_rate=None, pcie_share=None,
                duration_s=wall_s, finish=finish_reason,
                engine_generated=output_tokens, decode_ms=decode_ms))
            del self.requests[self.MAX_REQUESTS:]
            t = self.totals
            t["requests"] += 1
            t["prompt_tokens"] += prompt_tokens
            t["output_tokens"] += output_tokens
            t["reused"] += reused
            t["prompt_ms"] += prompt_ms
            t["decode_ms"] += decode_ms
            self.history["tok_s"].append(tok_s)
            self.history["prefill_tok_s_mean"].append(prefill_tps)
            for series in self.history.values():
                del series[:-self.MAX_HISTORY]
            self.state = "idle"
            self.prompt_read = 0
            self.prompt_total = 0
            self.generated = 0
            self.max_tokens = 0
            self.running = 0
            self._decode_start = 0.0
            # Keep the last measured speeds while idle: the Monitor reads the
            # last request's decode and prefill rates from here after a burst.
            self.tok_s = tok_s
            self.prefill_tok_s_mean = prefill_tps

    def snapshot(self, requests=False):
        """Return the dashboard JSON the host's parseEngineMetrics recognises."""
        with self.lock:
            result = dict(
                engine=dict(model=MODEL, max_context=self.capacity),
                live=dict(state=self.state, prompt_read=self.prompt_read,
                          prompt_total=self.prompt_total, generated=self.generated,
                          max_tokens=self.max_tokens, tok_s=self.tok_s,
                          prefill_tok_s_mean=self.prefill_tok_s_mean,
                          running=self.running, queued=self.queued),
                history={key: list(values) for key, values in self.history.items()},
                totals=dict(self.totals))
            if requests:
                result["requests"] = [dict(r) for r in self.requests]
            return result


class ChatFormat:
    def __init__(self, root):
        target = root / "packed-int4"
        self.tok = Tokenizer.from_file(str(target / "tokenizer.json"))
        self.bos = json.loads((target / "tokenizer_config.json").read_text())["bos_token"]
        source = (target / "chat_template.jinja").read_text()
        # Generation spans mark training labels only. Retain their whitespace rules.
        source = re.sub(r"{%- (?:end)?generation %}", "{%- set span = true %}", source)
        env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True)
        env.globals["raise_exception"] = fail
        self.template = env.from_string(source)

    def encode(self, messages, effort, date=None, policy=None, images=None):
        effort = normalize_effort(effort)
        policy = policy or Policy({})
        template_effort = effort
        if effort == "off":
            # The template has no off strength. Skip the analysis channel with
            # the recipient prefix instead and keep the template on its lightest
            # valid strength.
            policy.thinking = False
            template_effort = "low"
        messages = history(messages, images)
        # The native template has no tool_choice or thinking switch.
        # Restrict available schemas and prime the corresponding recipient.
        if policy.required:
            messages.append(dict(role="developer", content=(
                "You must call the appropriate provided function(s) now. "
                "Use a separate message for each call. Do not answer directly.")))
        if policy.tools and not policy.parallel:
            messages.append(dict(role="developer", content="Use at most one function call in this turn."))
        text = self.template.render(
            messages=messages, tools=policy.tools,
            reasoning_effort=template_effort, add_generation_prompt=True, bos_token=self.bos,
            current_date=date or datetime.now(timezone.utc).date().isoformat())
        return self.tok.encode(text + policy.prefix, add_special_tokens=False).ids

    def decode(self, ids, policy=None):
        channels = Channels(policy or Policy({}), lambda delta: None)
        channels.feed(self.tok.decode(ids, skip_special_tokens=False))
        return channels.finish()[0]


class Runner:
    def __init__(self, args, telemetry=None):
        self.args = args
        self.telemetry = telemetry
        self.format = ChatFormat(args.model_dir)
        self.vision = None
        cmd = [str(args.runner.resolve()), str(args.model_dir), "--serve-stdio",
               "--gpus", str(args.gpus), "--capacity", str(args.capacity)]
        if getattr(args, "gpu_embed", False):
            cmd.append("--gpu-embed")
        if getattr(args, "no_draft", False):
            cmd.append("--no-draft")
        for flag in ("cvec", "cvec_scale", "cvec_layers", "gguf", "draft_gguf", "kv_type", "vram_budget"):
            value = getattr(args, flag, None)
            if value is not None:
                cmd.extend(["--" + flag.replace("_", "-"), str(value)])
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True, bufsize=1)
        try:
            line = self.proc.stdout.readline()
            if not line:
                detail = ""
                try:
                    detail = (self.proc.stderr.read() or "").strip()
                except Exception:
                    pass
                try:
                    self.proc.wait(timeout=3)
                except Exception:
                    pass
                code = self.proc.poll()
                raise RuntimeError(f"runner exited (code {code})" + (": " + detail if detail else ""))
            if not json.loads(line).get("ready"):
                raise RuntimeError("runner failed to initialize")
        except BaseException:
            self.close()
            raise
        def drain():
            try:
                for chunk in self.proc.stderr:
                    sys.stderr.write(chunk)
                    sys.stderr.flush()
            except (OSError, ValueError):
                pass
            if os.environ.get("GLIMMER_DEBUG") == "1":
                code = self.proc.poll()
                if code is None:
                    try:
                        code = self.proc.wait(timeout=5)
                    except Exception:
                        pass
                print(f"runner stderr closed (exit code {code})", file=sys.stderr, flush=True)
        threading.Thread(target=drain, daemon=True).start()

    def read(self):
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("runner exited")
        return json.loads(line)

    def close(self):
        try:
            if self.proc.poll() is None:
                self.proc.stdin.write("QUIT\n")
        except (BrokenPipeError, OSError, ValueError):
            pass
        try:
            self.proc.stdin.close()
        except (BrokenPipeError, OSError, ValueError):
            pass
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        try:
            self.proc.stdout.close()
        except (BrokenPipeError, OSError, ValueError):
            pass
        if self.vision is not None:
            try:
                self.vision.close()
            except Exception:
                pass
            self.vision = None

    def complete(self, request, send=None):
        if not isinstance(request, dict):
            fail("expected a JSON object")
        if request.get("model", MODEL) != MODEL:
            fail("unknown model")
        if request.get("n", 1) != 1 or request.get("response_format"):
            fail("expected one completion without response_format")
        stream = request.get("stream", False)
        opts = request.get("stream_options")
        if opts is None:
            opts = {}
        if type(stream) is not bool or not isinstance(opts, dict):
            fail("invalid stream options")
        if type(opts.get("include_usage", False)) is not bool:
            fail("include_usage must be boolean")
        if stream and send is None:
            fail("stream requires an event sink")
        limit = request.get("max_completion_tokens", request.get("max_tokens", self.args.max_tokens))
        if type(limit) is not int or limit < 1:
            fail("max_tokens must be a positive integer")
        policy = Policy(request)
        effort = request.get("reasoning_effort")
        if effort is None:
            kwargs = request.get("chat_template_kwargs")
            if isinstance(kwargs, dict):
                effort = kwargs.get("reasoning_effort")
        if effort is None:
            effort = self.args.reasoning_effort
        urls = []
        ids = self.format.encode(request.get("messages"), effort, policy=policy, images=urls)
        if urls:
            if self.vision is None:
                from glimmer_vision import Vision
                self.vision = Vision(self.args.model_dir, self.args.vision_device,
                                     getattr(self.args, "vision_idle", 300))
            ids, images = self.vision.prepare(ids, urls, self.format.tok)
        room = self.args.capacity - 16 - len(ids)
        if room < 1:
            fail("prompt exceeds capacity minus 16 reserved tokens")
        # Agents often ask for 32K-128K output regardless of prompt size.
        # Fit the requested budget to the remaining window (like the desktop
        # host's fit_max_tokens) instead of rejecting the whole request.
        if limit > room:
            limit = room
        params = {k: request[k] for k in ("temperature", "top_k", "top_p", "min_p", "seed")
                  if request.get(k) is not None}
        if "seed" in params and (type(params["seed"]) is not int or
                                 not -(2**63) <= params["seed"] < 2**64):
            fail("seed must be a 64-bit integer")
        feedback = bool(policy.stops)
        params.update(ids=ids, max_tokens=limit, stream=stream or feedback,
                      feedback=feedback, reuse=request.get("prefix_cache", True))
        meta = dict(id="chatcmpl-" + uuid.uuid4().hex, created=int(time.time()), model=MODEL)

        def chunk(delta, finish=None):
            if stream:
                send(dict(**meta, object="chat.completion.chunk",
                          choices=[dict(index=0, delta=delta, finish_reason=finish)]))

        channels = Channels(policy, chunk)
        decoder = DecodeStream(skip_special_tokens=False)
        telemetry = self.telemetry
        if telemetry:
            telemetry.begin(len(ids), limit)
        if urls:
            params["image_rows"] = sum(h * w for _, _, (h, w) in images)
            payload, vision_stats = self.vision.features(images)
            if len(payload) != params["image_rows"] * 6656 * 2:
                raise RuntimeError("unexpected image embedding size")
        emitted = 0

        def read_row():
            # The runner reports finished prefill chunks before it emits any
            # token. Consume those lines for the live Monitor reading.
            while True:
                row = self.read()
                if "prefill" in row and isinstance(row["prefill"], list):
                    if telemetry:
                        telemetry.prefill(row["prefill"][0], row["prefill"][1], row.get("elapsed_s"))
                    continue
                return row

        try:
            self.proc.stdin.write(json.dumps(params, allow_nan=False) + "\n")
            row = read_row()
            if "error" in row:
                fail(row["error"])
            if urls:
                if row.get("image_bytes") != len(payload):
                    raise RuntimeError("incompatible image protocol")
                self.proc.stdin.buffer.write(payload)
                self.proc.stdin.buffer.flush()
                row = read_row()
            # Always drain the current response on disconnect or malformed output.
            # A subsequent client must never consume the previous turn's IDs.
            try:
                chunk({"role": "assistant"})
                while "delta" in row:
                    text = "".join(decoder.step(self.format.tok, i) or "" for i in row["delta"])
                    channels.feed(text)
                    emitted += len(row["delta"])
                    if telemetry:
                        telemetry.progress(emitted)
                    if feedback:
                        self.proc.stdin.write("stop\n" if channels.stopped else "next\n")
                    row = read_row()
            finally:
                while "delta" in row and self.proc.poll() is None:
                    emitted += len(row["delta"])
                    if telemetry:
                        telemetry.progress(emitted)
                    if feedback:
                        self.proc.stdin.write("stop\n")
                    row = read_row()
            output = row.pop("ids")
            if not params["stream"]:
                channels.feed(self.format.tok.decode(output, skip_special_tokens=False))
            message, finish = channels.finish()
            usage = dict(prompt_tokens=len(ids), completion_tokens=len(output),
                         total_tokens=len(ids) + len(output),
                         prompt_tokens_details=dict(cached_tokens=row["cached_tokens"]))
            row["prefill_ms"] = row["pp_s"] * 1000
            if urls:
                row.update(vision_stats)
            if telemetry:
                telemetry.finish(row, usage, finish)
            if stream:
                chunk({}, finish)
                if opts.get("include_usage"):
                    send(dict(**meta, object="chat.completion.chunk", choices=[], usage=usage, timings=row))
                return
            return dict(**meta, object="chat.completion",
                        choices=[dict(index=0, message=message, finish_reason=finish)],
                        usage=usage, timings=row)
        except BaseException:
            if telemetry:
                telemetry.abort()
            raise


class Engine:
    """Owns the runner process. It can be unloaded, loaded again or stopped over HTTP.

    Unloading closes the runner and frees the graphics memory while the HTTP service stays
    up; loading starts the runner again with the same arguments; shutdown stops the service.
    """

    def __init__(self, args, telemetry=None):
        self.args = args
        self.telemetry = telemetry
        self.lock = threading.Lock()
        self.state = "running"
        self.runner = Runner(args, telemetry)

    @property
    def loaded(self):
        runner = self.runner
        return runner is not None and runner.proc.poll() is None

    def status(self):
        loaded = self.loaded
        state = self.state
        if state == "running" and not loaded:
            state = "error"
        return loaded, state

    def complete(self, request, send=None):
        with self.lock:
            if self.runner is None or self.runner.proc.poll() is not None:
                raise RuntimeError("model is unloaded; load it first")
            return self.runner.complete(request, send)

    def unload(self):
        with self.lock:
            runner, self.runner = self.runner, None
            self.state = "unloaded"
            if runner is not None:
                if self.telemetry:
                    self.telemetry.abort()
                runner.close()

    def load(self):
        with self.lock:
            if self.runner is not None and self.runner.proc.poll() is None:
                self.state = "running"
                return
            self.state = "loading"
            try:
                self.runner = Runner(self.args, self.telemetry)
                self.state = "running"
            except Exception:
                traceback.print_exc()
                self.runner = None
                self.state = "unloaded"
                raise

    def close(self):
        with self.lock:
            runner, self.runner = self.runner, None
            self.state = "stopped"
            if runner is not None:
                if self.telemetry:
                    self.telemetry.abort()
                try:
                    runner.close()
                except Exception:
                    pass


class Handler(BaseHTTPRequestHandler):
    def handle(self):
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError):
            # A client can leave while queued behind another completion.
            self.close_connection = True

    def setup(self):
        super().setup()
        self.connection.settimeout(30)

    def log_message(self, format, *args):
        # The Strata host polls /metrics and /v1/status every second; echoing
        # each request floods the console window. Set GLIMMER_ACCESS_LOG=1 to
        # get the default access log back when debugging.
        if os.environ.get("GLIMMER_ACCESS_LOG") == "1":
            super().log_message(format, *args)

    def reply(self, status, body):
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def error(self, status, message):
        data = json.dumps({"error": {"message": message, "code": status}}, ensure_ascii=False).encode()
        self.send_response(status)
        if status == 401:
            self.send_header("WWW-Authenticate", 'Bearer realm="glimmer"')
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def authorized(self):
        expected = getattr(self.server, "api_key", None)
        if not expected:
            return True
        header = self.headers.get("Authorization", "")
        supplied = header[7:].strip() if header.lower().startswith("bearer ") else ""
        if not supplied:
            supplied = self.headers.get("x-api-key", "").strip()
        return bool(supplied) and hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8"))

    def do_GET(self):
        engine = self.server.engine
        if self.path == "/health":
            # The service is alive even while the model is unloaded: the launcher uses this to
            # decide whether another engine is already running on this port.
            loaded, state = engine.status()
            self.reply(200, {"status": "ok", "loaded": loaded, "state": state})
            return
        if not self.authorized():
            return self.error(401, "invalid or missing API key")
        if self.path == "/v1/status":
            # The app host adopts this worker when /v1/status answers with
            # service "strata" (see app/host/server/inference.mjs).
            loaded, state = engine.status()
            self.reply(200, dict(
                service="strata",
                model=MODEL,
                context=dict(native=engine.args.capacity),
                loaded=loaded,
                state=state,
                dialects=[],
            ))
        elif self.path == "/v1/models":
            self.reply(200, dict(object="list", data=[
                dict(id=MODEL, object="model", created=0, owned_by="local")]))
        elif self.path == "/metrics" or self.path.startswith("/metrics?"):
            # Strata's host polls this for the Monitor. `?requests=all` adds the finished
            # request history; a plain poll stays small. The shape is the original Strata
            # dashboard, which the host's parseEngineMetrics recognises without estimating.
            with_requests = "requests=all" in self.path
            self.reply(200, self.server.telemetry.snapshot(requests=with_requests))
        else:
            self.error(404, "unknown endpoint")

    def do_POST(self):
        if not self.authorized():
            return self.error(401, "invalid or missing API key")
        engine = self.server.engine
        if self.path == "/v1/unload":
            engine.unload()
            return self.reply(200, dict(ok=True, loaded=False))
        if self.path == "/v1/load":
            try:
                engine.load()
            except Exception as exc:
                return self.error(503, str(exc))
            return self.reply(200, dict(ok=True, loaded=True))
        if self.path == "/v1/shutdown":
            self.reply(200, dict(ok=True))
            self.close_connection = True
            server = self.server

            def stop():
                engine.close()
                server.shutdown()

            threading.Thread(target=stop, daemon=True).start()
            return
        if self.path != "/v1/chat/completions":
            return self.error(404, "unknown endpoint")
        started = False

        def event(value):
            nonlocal started
            if not started:
                started = True
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.end_headers()
            data = json.dumps(value) if value is not None else "[DONE]"
            self.wfile.write(("data: " + data + "\n\n").encode())
            self.wfile.flush()

        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 16 << 20:
                fail("expected a nonempty request up to 16 MiB")
            result = engine.complete(json.loads(self.rfile.read(size)), event)
            if started:
                return event(None)
        except (ValueError, RecursionError) as exc:
            sys.stderr.write(f"rejected request: {exc}\n")
            sys.stderr.flush()
            if started:
                event(dict(error=dict(message=str(exc), code=400)))
                return event(None)
            return self.error(400, str(exc))
        except (RuntimeError, OSError) as exc:
            if os.environ.get("GLIMMER_DEBUG") == "1":
                traceback.print_exc()
            if started:
                return
            return self.error(503, str(exc))
        self.reply(200, result)


def chat(runner, prompt):
    history = []
    while True:
        try:
            text = prompt if prompt is not None else input("> ")
        except EOFError:
            return
        history.append({"role": "user", "content": text})
        try:
            response = runner.complete({"messages": history})
        except ValueError as exc:
            history.pop()
            if prompt is not None:
                raise
            print(exc, file=sys.stderr)
            continue
        choice = response["choices"][0]
        answer = choice["message"]["content"]
        print(answer, flush=True)
        stats = response["timings"]
        print(f"{response['usage']['completion_tokens']} tokens, {stats['tok_s']:.2f} tok/s decode, "
              f"{stats['wall_s']:.3f} s total, {choice['finish_reason']}", file=sys.stderr)
        if prompt is not None:
            return
        history.append(dict(role="assistant", content=answer))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("chat", "serve"))
    parser.add_argument("--model-dir", required=True, type=Path)
    parser.add_argument("--gguf", type=Path, help="Target GGUF; the tokenizer still comes from --model-dir")
    parser.add_argument("--draft-gguf", type=Path, help="DFlash-2 Q4_K instead of packed-int4-assistant")
    parser.add_argument("--no-draft", action="store_true", help="GGUF target alone, saves about 2.2 GiB")
    parser.add_argument("--kv-type", choices=("q4", "int8", "auto"), help="Global KV cache. int8 by default for GGUF, q4 for packed INT4")
    parser.add_argument("--vram-budget", help="Fit the KV type and prefill width, for example 12G")
    parser.add_argument("--gpu-embed", action="store_true", help="Keep GGUF token embeddings on each device")
    parser.add_argument("--runner", type=Path, default=Path("build/glimmer_runner"))
    parser.add_argument("--gpus", type=int, choices=(1, 2, 4), default=1)
    parser.add_argument("--vision-device", choices=("auto", "gpu", "cpu"), default="auto")
    parser.add_argument("--vision-idle", type=int, default=300,
                        help="Seconds without image requests before the CPU encoder weights are released (0 keeps them loaded)")
    parser.add_argument("--capacity", "--max-context", "--max-ctx", type=int, default=12288)
    parser.add_argument("--max-tokens", type=int, default=2048)
    parser.add_argument("--reasoning-effort", choices=EFFORTS, default="low")
    parser.add_argument("--cvec", type=Path)
    parser.add_argument("--cvec-scale", type=float)
    parser.add_argument("--cvec-layers")
    parser.add_argument("--prompt")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18000)
    parser.add_argument("--api-key", default=os.environ.get("GLIMMER_API_KEY") or None)
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    telemetry = Telemetry(args.capacity)
    engine = Engine(args, telemetry)
    try:
        if args.command == "chat":
            chat(engine, args.prompt)
        else:
            with ThreadingHTTPServer((args.host, args.port), Handler) as server:
                # One runner has one stdio pipe: completions, unload and load share engine.lock.
                # The metrics GET does no runner work, so it still answers while a completion streams.
                server.engine = engine
                server.telemetry = telemetry
                server.api_key = args.api_key
                print(f"Serving on {server.server_address}", file=sys.stderr, flush=True)
                server.serve_forever()
    finally:
        engine.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
