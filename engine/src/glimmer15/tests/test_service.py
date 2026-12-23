"""CPU tests for the Glimmer HTTP service lifecycle: status, unload, load and shutdown.

No GPU or model directory is needed: the runner process is replaced by a fake one.
Run from engine/src/glimmer15: python tests/test_service.py
"""
import http.client
import json
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import glimmer_serve


class FakeProc:
    def __init__(self):
        self.alive = True

    def poll(self):
        return None if self.alive else 0


class FakeRunner:
    created = 0

    def __init__(self, args, telemetry=None):
        FakeRunner.created += 1
        self.args = args
        self.proc = FakeProc()
        self.closed = False

    def close(self):
        if not self.closed:
            self.closed = True
            self.proc.alive = False

    def complete(self, request, send=None):
        return {"choices": [{"index": 0, "message": {"role": "assistant", "content": "ok"},
                             "finish_reason": "stop"}]}


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.real_runner = glimmer_serve.Runner
        glimmer_serve.Runner = FakeRunner
        FakeRunner.created = 0
        self.args = SimpleNamespace(capacity=32768, max_tokens=256, reasoning_effort="medium")
        self.telemetry = glimmer_serve.Telemetry(self.args.capacity)
        self.engine = glimmer_serve.Engine(self.args, self.telemetry)
        self.server = glimmer_serve.ThreadingHTTPServer(("127.0.0.1", 0), glimmer_serve.Handler)
        self.server.engine = self.engine
        self.server.telemetry = self.telemetry
        self.server.api_key = None
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.engine.close()
        self.server.shutdown()
        self.server.server_close()
        glimmer_serve.Runner = self.real_runner

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            payload = None if body is None else json.dumps(body).encode()
            sent = dict(headers or {})
            if payload is not None:
                sent["Content-Type"] = "application/json"
                sent["Content-Length"] = str(len(payload))
            conn.request(method, path, body=payload, headers=sent)
            response = conn.getresponse()
            data = response.read()
            return response.status, (json.loads(data) if data else None)
        finally:
            conn.close()

    def test_lifecycle(self):
        status, health = self.request("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(health, {"status": "ok", "loaded": True, "state": "running"})
        first = self.engine.runner
        status, state = self.request("GET", "/v1/status")
        self.assertEqual(status, 200)
        self.assertEqual((state["service"], state["model"], state["loaded"], state["state"]),
                         ("strata", "muse-glimmer", True, "running"))
        self.assertEqual(state["context"], {"native": 32768})

        # Unload frees the runner but keeps the HTTP service answering.
        status, out = self.request("POST", "/v1/unload")
        self.assertEqual((status, out), (200, {"ok": True, "loaded": False}))
        self.assertTrue(first.closed)
        status, health = self.request("GET", "/health")
        self.assertEqual((status, health["loaded"], health["state"]), (200, False, "unloaded"))
        status, state = self.request("GET", "/v1/status")
        self.assertEqual((status, state["loaded"], state["state"]), (200, False, "unloaded"))
        status, error = self.request("POST", "/v1/chat/completions", {"messages": [{"role": "user", "content": "hi"}]})
        self.assertEqual(status, 503)
        self.assertIn("unloaded", error["error"]["message"])

        # Load starts a fresh runner and chat works again.
        status, out = self.request("POST", "/v1/load")
        self.assertEqual((status, out), (200, {"ok": True, "loaded": True}))
        self.assertEqual(FakeRunner.created, 2)
        status, state = self.request("GET", "/v1/status")
        self.assertEqual((status, state["loaded"], state["state"]), (200, True, "running"))
        status, chat = self.request("POST", "/v1/chat/completions", {"messages": [{"role": "user", "content": "hi"}]})
        self.assertEqual(status, 200)
        self.assertEqual(chat["choices"][0]["message"]["content"], "ok")

        # Shutdown answers, closes the runner and stops the HTTP server.
        status, out = self.request("POST", "/v1/shutdown")
        self.assertEqual((status, out), (200, {"ok": True}))
        self.thread.join(10)
        self.assertFalse(self.thread.is_alive())
        self.assertEqual(self.engine.state, "stopped")
        self.assertFalse(self.engine.loaded)
        with self.assertRaises(OSError):
            self.request("GET", "/health")

    def test_api_key_protects_control(self):
        self.server.api_key = "secret"
        status, _ = self.request("GET", "/health")
        self.assertEqual(status, 200)
        status, _ = self.request("POST", "/v1/unload")
        self.assertEqual(status, 401)
        self.assertTrue(self.engine.loaded)
        status, _ = self.request("POST", "/v1/unload", headers={"Authorization": "Bearer wrong"})
        self.assertEqual(status, 401)
        self.assertTrue(self.engine.loaded)
        status, _ = self.request("POST", "/v1/load")
        self.assertEqual(status, 401)
        status, _ = self.request("POST", "/v1/unload", headers={"Authorization": "Bearer secret"})
        self.assertEqual(status, 200)
        self.assertFalse(self.engine.loaded)
        status, _ = self.request("POST", "/v1/shutdown")
        self.assertEqual(status, 401)
        self.assertTrue(self.thread.is_alive())


class EffortTest(unittest.TestCase):
    def test_off_and_aliases(self):
        self.assertEqual(glimmer_serve.EFFORTS, ("off", "low", "medium", "high", "xhigh"))
        self.assertEqual(glimmer_serve.normalize_effort("none"), "off")
        self.assertEqual(glimmer_serve.normalize_effort("OFF"), "off")
        self.assertEqual(glimmer_serve.normalize_effort("max"), "xhigh")
        self.assertEqual(glimmer_serve.normalize_effort("xhigh"), "xhigh")
        with self.assertRaises(ValueError):
            glimmer_serve.normalize_effort("ultra")


if __name__ == "__main__":
    unittest.main()
