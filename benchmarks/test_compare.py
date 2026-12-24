# SPDX-License-Identifier: EUPL-1.2
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from compare import compare, generate, percentile

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass
    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(200)
        self.end_headers()
        if self.path == "/api/generate":
            assert data["raw"] is True
            if data["prompt"] == "empty":
                self.wfile.write(b'{"response":"","done":true,"done_reason":"stop","eval_count":0}\n')
                return
            if data["prompt"] == "missing":
                self.wfile.write(b'{"response":"hello","done":false}\n')
                self.wfile.write(b'{"response":"","done":true}\n')
                return
            frames = [{"response":"hello","done":False},
                      {"response":" world","done":False},
                      {"response":"","done":True,"prompt_eval_count":4,"eval_count":2,"done_reason":"stop"}]
            for frame in frames:
                self.wfile.write(json.dumps(frame).encode()+b"\n")
        elif self.path == "/completion":
            assert data["n_predict"] > 0
            frames = [{"content":"hello","stop":False}, {"content":" world","stop":False},
                      {"content":"","stop":True,"stop_type":"eos","tokens_evaluated":4,
                       "tokens_predicted":2,"truncated":False,"timings":{"predicted_n":2}}]
            for frame in frames:
                self.wfile.write(b"data: "+json.dumps(frame).encode()+b"\n\n")
        else:
            assert data["stream_options"]["include_usage"] is True
            frames = [{"choices":[{"text":"hello","finish_reason":None}]},
                      {"choices":[{"text":" world","finish_reason":"stop"}]},
                      {"choices":[],"usage":{"prompt_tokens":4,"completion_tokens":2}}]
            for frame in frames:
                self.wfile.write(b"data: "+json.dumps(frame).encode()+b"\n\n")
            self.wfile.write(b"data: [DONE]\n\n")

class TestCompare(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
    def engine(self, name):
        return {"name":name,"port":self.server.server_port,"version":"test",
                "model":"fixture","model_revision":"fixture","weights_sha256":"a"*64,
                "tokenizer_sha256":"b"*64,"quantization":"fixture","backend":"mock",
                "device":"mock","launch_config":"mock","license":"EUPL-1.2","context":1024}
    def test_adapters(self):
        for name in ("ollama","llama.cpp","vllm","stratotensor"):
            result = generate(self.engine(name), "test", 4, 5)
            self.assertEqual(result["output_tokens"], 2)
            self.assertEqual(result["prompt_tokens_reported"], 4)
            self.assertGreaterEqual(result["e2e_ms"], result["ttft_ms"])
    def test_report_never_ranks_mock(self):
        config = {"engines":[self.engine("ollama"),self.engine("vllm")],
                  "hardware":"mock","cache_policy":"mock"}
        report = compare(config, ["test"], 2, 4, 5)
        self.assertFalse(report["ranking_eligible"])
        self.assertEqual(report["missing_engines"], ["llama.cpp","stratotensor"])
        self.assertEqual(len(report["results"][0]["samples"]), 2)
        row=report["results"][0]
        self.assertEqual(row["ttft_samples"],2)
        self.assertEqual(row["first_request"]["output_tokens"],2)
        self.assertFalse(report["first_request_cache_verified"])
        self.assertTrue(report["matching"]["warm_prompt_checks"][0]["matching_outputs"])
        self.assertEqual(report["matching"]["metadata_differences"],[])
        self.assertEqual(row["ttft_p99_ms"],max(s["ttft_ms"] for s in row["samples"]))
        self.assertEqual(percentile(range(1,101),.99),99)

    def test_missing_evidence_and_unmatched_metadata(self):
        engines=[self.engine("ollama"),dict(self.engine("vllm"),quantization="other")]
        report=compare(dict(engines=engines,hardware="mock",cache_policy="mock"),["empty","missing"],2,4,5)
        self.assertEqual(report["matching"]["metadata_differences"],["quantization"])
        self.assertIsNone(report["results"][0]["ttft_p99_ms"])
        self.assertEqual(report["results"][0]["ttft_samples"],0)
        self.assertFalse(report["matching"]["warm_prompt_checks"][0]["matching_outputs"])
        self.assertFalse(report["matching"]["warm_prompt_checks"][1]["matching_token_counts"])
        self.assertFalse(report["matching"]["warm_prompt_checks"][1]["matching_stops"])
        self.assertFalse(report["ranking_eligible"])

    def test_invalid_engine(self):
        with self.assertRaises(ValueError):
            generate(self.engine("unknown"), "test", 4, 5)
    def test_empty_and_unknown_counts(self):
        empty = generate(self.engine("ollama"), "empty", 4, 5)
        self.assertIsNone(empty["ttft_ms"])
        self.assertIsNone(empty["prompt_tokens_reported"])
        self.assertEqual(empty["output_tokens"], 0)
        self.assertFalse(empty["visible_output"])
        missing = generate(self.engine("ollama"), "missing", 4, 5)
        self.assertIsNone(missing["output_tokens"])
        self.assertIsNone(missing["e2e_output_tokens_s"])
        self.assertEqual(missing["finish_reason"], "unspecified")
    def test_budget(self):
        with self.assertRaises(ValueError):
            generate(self.engine("ollama"), "test", 1, 5)
if __name__ == "__main__":
    unittest.main()
