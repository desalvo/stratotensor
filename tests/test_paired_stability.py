# SPDX-License-Identifier: EUPL-1.2
"""Bounded loopback stress for paired GPU/NPU admission and cancellation."""
import http.client
import json
import os
from pathlib import Path
import secrets
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from reference_service import Unavailable, create_server


class Provider:
    """Hold both sides of the completion boundary independently of Stop."""
    def __init__(self, text, fault=False):
        self.text = text
        self.fault = fault
        self.ready = threading.Event()
        self.finish = threading.Event()

    def stream(self, operation, prompt, n, emit, cancelled):
        if not self.ready.wait(5) or self.fault:
            raise Unavailable("simulated provider failure")
        # A provider may already have decided to return success at Stop.
        emit(dict(type="completion", text=self.text, generated_tokens=1))
        if not self.finish.wait(5):
            raise Unavailable("test timeout")
        return dict(native_generated_tokens=1, prompt_tokens=4, seconds=.1, finish_reason="length")


class PairedStability(unittest.TestCase):
    def test_paired_stop_boundary_and_isolation(self):
        providers = {}
        loading, loaded = threading.Event(), threading.Event()
        def select(profile, messages, resident_only=False):
            device = profile["device"]
            self.assertEqual(resident_only, device in ("gpu", "npu"))
            if device == "cold":
                loading.set()
                if not loaded.wait(4):
                    raise Unavailable("test timeout")
            return providers[device]

        models = SimpleNamespace(
            paired_lane=lambda profile: profile["device"],
            select=select)
        token = secrets.token_hex(32)
        with patch.dict(os.environ, STRATO_PAIRED_CHAT="1"):
            server = create_server(SimpleNamespace(alive=True), token, 0, models)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, args=(.02,))
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.shutdown)

        def post(path, body, scope=None):
            headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
            if scope:
                headers["X-Strato-Pair"] = scope
            conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            conn.request("POST", "/v1/" + path, json.dumps(body), headers)
            return conn.getresponse()

        def start(rid, device, scope):
            return post("stream", dict(profile=dict(device=device), request_id=rid, max_new_tokens=1,
                        messages=[dict(role="system", content="Be brief"), dict(role="user", content=device)]), scope)

        def stopped(rid, status):
            with post("cancel", dict(request_id=rid)) as response:
                self.assertEqual(response.status, status)
                self.assertEqual(json.load(response), {"accepted": status == 202})

        def busy(rid, device, scope):
            with start(rid, device, scope) as response:
                self.assertEqual(response.status, 429)
                response.read()

        # Reuse IDs and scopes on each round, alternating the first lane.
        a, b = "1" * 32, "2" * 32
        x, y = "a" * 64, "b" * 64
        # A stop accepted during a cold load must not start generation or
        # invent a prompt length for a request the worker never saw.
        providers["cold"] = SimpleNamespace(stream=lambda *args: self.fail("unexpected generation"))
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(start, a, "cold", None)
            try:
                self.assertTrue(loading.wait(3))
                stopped(a, 202)
                busy(b, "npu", y)
            finally:
                loaded.set()
            with pending.result(timeout=3) as response:
                self.assertEqual(json.loads(response.readline()), dict(type="start", request_id=a))
                self.assertEqual(json.loads(response.read()), dict(type="done", generated_tokens=0,
                    native_generated_tokens=0, prompt_tokens=0, seconds=0, finish_reason="cancelled"))
        # The verified GPU + NPU profile owns both resources exclusively.
        # Its public answer crosses the same Stop boundary as a single lane.
        for cancel in (True, False):
            combined = providers["draft"] = Provider("verified")
            try:
                with start(a, "draft", None) as response:
                    self.assertEqual(json.loads(response.readline())["type"], "start")
                    busy(b, "npu", y)
                    if cancel:
                        stopped(a, 202)
                    combined.ready.set()
                    self.assertEqual(json.loads(response.readline())["text"], "" if cancel else "verified")
                    stopped(a, 409)
                    busy(b, "gpu", x)
                    combined.finish.set()
                    self.assertEqual(json.loads(response.read())["finish_reason"], "cancelled" if cancel else "length")
            finally:
                combined.ready.set()
                combined.finish.set()
        for i in range(48):
            first, second = ("gpu", "npu") if i % 2 else ("npu", "gpu")
            left = providers[first] = Provider("discard " + str(i))
            right = providers[second] = Provider("peer " + str(i), i % 3 == 0)
            try:
                with start(a, first, x) as one:
                    self.assertEqual(json.loads(one.readline()), {"type": "start", "request_id": a})
                    busy(a, second, y)
                    busy(b, second, x)
                    busy(b, first, y)
                    with start(b, second, y) as two:
                        self.assertEqual(json.loads(two.readline()), {"type": "start", "request_id": b})
                        stopped(a, 202)
                        stopped(a, 202)
                        left.ready.set()
                        self.assertEqual(json.loads(one.readline()), dict(type="completion", generated_tokens=1, text=""))
                        stopped(a, 409)
                        busy(a, first, x)
                        left.finish.set()
                        right.ready.set()
                        self.assertEqual(json.loads(one.read())["finish_reason"], "cancelled")
                        if right.fault:
                            self.assertEqual(json.loads(two.read()), dict(type="error", error="inference unavailable"))
                        else:
                            self.assertEqual(json.loads(two.readline())["text"], right.text)
                            stopped(b, 409)
                            right.finish.set()
                            self.assertEqual(json.loads(two.read())["finish_reason"], "length")
                        stopped(a, 409)
                        stopped(b, 409)
            finally:
                for provider in (left, right):
                    provider.ready.set()
                    provider.finish.set()


if __name__ == "__main__":
    unittest.main()
