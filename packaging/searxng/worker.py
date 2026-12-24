# SPDX-License-Identifier: AGPL-3.0-or-later
"""One search, no listening socket and no SearXNG web application."""
import json
import logging
import os
from pathlib import Path
import resource
import secrets
import signal
import socket
import sys
import time

ROOT = Path(__file__).resolve().parent
ENGINES = ("google", "bing")


def start():
    sys.path.insert(0, str(ROOT/"vendor"))
    os.environ.update(SEARXNG_SETTINGS_PATH=str(ROOT/"settings.yml"),
                      SEARXNG_SECRET=secrets.token_urlsafe(48))
    from searx import settings
    from searx.search import initialize, PROCESSORS
    if {e["name"] for e in settings["engines"]} != set(ENGINES):
        raise RuntimeError("unexpected engines")
    initialize(check_network=False, enable_metrics=False)
    if not all(PROCESSORS.get(name) for name in ENGINES):
        raise RuntimeError("engine unavailable")


def lookup(data):
    from flask import Flask
    from searx.search import Search
    from searx.search.models import EngineRef, SearchQuery
    if data == {"action":"check"}:
        return {"ready":True, "engines":list(ENGINES)}
    if set(data) != {"engine", "terms"} or data["engine"] not in ENGINES:
        raise ValueError("invalid engine")
    terms = data["terms"]
    if not isinstance(terms, str) or not 1 <= len(terms) <= 160 or not terms.isprintable():
        raise ValueError("invalid query")
    name = data["engine"]
    # SearXNG copies the request context for its engine threads. No HTTP
    # listener, query parser, bang commands, suggestions or user plugins.
    with Flask(__name__).test_request_context("/search"):
        task = Search(SearchQuery(terms, [EngineRef(name, "general")], safesearch=1, timeout_limit=4.0))
        task.start_time = time.perf_counter()
        task.search_standard()
        rows = []
        for hit in task.result_container.get_ordered_results()[:20]:
            if hit.engine == name and isinstance(hit.url, str) and 1 <= len(hit.url) <= 2048:
                rows.append(dict(engine=name, url=hit.url))
        if not rows and task.result_container.unresponsive_engines:
            errors = {item.error_type.split(".")[-1] for item in task.result_container.unresponsive_engines}
            for kind, reason in (("SearxEngineCaptchaException","challenge"),
                                 ("SearxEngineTooManyRequestsException","rate"),
                                 ("SearxEngineAccessDeniedException","denied")):
                if kind in errors:
                    return {"reason":reason}
            return {"reason":"temporary"}
        return {"results":rows}


def main():
    signal.alarm(9)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CPU, (6, 6))
    resource.setrlimit(resource.RLIMIT_FSIZE, (16*1024**2, 16*1024**2))
    logging.disable(logging.CRITICAL)
    with socket.socket(fileno=int(sys.argv[1])) as channel:
        channel.settimeout(8)
        with channel.makefile("rb") as stream:
            raw = stream.read(2049)
        if not 0 < len(raw) <= 2048:
            raise ValueError("request size")
        start()
        output = json.dumps(lookup(json.loads(raw)), ensure_ascii=False).encode()
        if len(output) > 65536:
            raise ValueError("response size")
        channel.sendall(output)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Studio discards stderr. Offline tests need a stage without payloads.
        import traceback
        for frame in traceback.extract_tb(exc.__traceback__):
            print(Path(frame.filename).name, frame.lineno, file=sys.stderr, flush=True)
        print(type(exc).__name__, file=sys.stderr, flush=True)
        os._exit(1)
    # The complete socket frame is sent and closed. Terminate any outstanding
    # network threads rather than carrying work into another request.
    os._exit(0)
