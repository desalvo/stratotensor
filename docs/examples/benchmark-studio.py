# SPDX-License-Identifier: EUPL-1.2
"""Repeat Studio benchmarks over local loopback. Write JSON to stdout."""
import argparse
import getpass
import http.client
import json
import statistics
import sys


def compare(call, catalog, name, repeats, counts):
    model = next((m for m in catalog["models"] if m["installed"] and m["id"] == name), None)
    if not model:
        raise ValueError("Select an installed model from --list")
    if any(n < 1 or n > catalog["maxThreads"] for n in counts):
        raise ValueError("Invalid thread count for this server")
    for device in model["devices"]:
        for n in sorted(set(counts)) if device == "cpu" else [0]:
            profile = dict(model=name, device=device, threads=n)
            runs = []
            try:
                for i in range(repeats + 1):
                    data = call({"action": "benchmark", "profile": profile})
                    if any(data.get(k) != v for k, v in profile.items()):
                        raise ValueError("Server returned a different profile")
                    if i:
                        runs.append(data)
                yield dict(**profile, medianTokensPerSecond=statistics.median(r["rate"] for r in runs),
                           runs=runs)
            except RuntimeError as error:
                yield dict(**profile, error=str(error), runs=runs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--user", required=True)
    parser.add_argument("--mfa", action="store_true")
    parser.add_argument("--repeat", type=int, choices=range(1, 11), default=3)
    parser.add_argument("--threads", type=int, nargs="+")
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--list", action="store_true")
    selection.add_argument("--model")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or not sys.stdin.isatty():
        parser.error("Use an interactive terminal and a valid local port")
    headers = {"Content-Type": "application/json"}

    def post(path, payload):
        link = http.client.HTTPConnection("127.0.0.1", args.port, timeout=250)
        try:
            link.request("POST", "/api/v1/" + path, json.dumps(payload).encode(), headers)
            reply = link.getresponse()
            if reply.status != 200:
                raise RuntimeError(f"{path} returned HTTP {reply.status}")
            return json.loads(reply.read(1048576))
        finally:
            link.close()

    auth = dict(name=args.user, password=getpass.getpass())
    if args.mfa:
        auth["otp"] = getpass.getpass("OTP ")
    headers["Authorization"] = "Bearer " + post("account/login", auth)["token"]
    auth.clear()
    try:
        def call(data):
            return post("server/models", data)
        catalog = call({"action": "list"})
        if args.list:
            print(json.dumps(catalog, indent=2))
            return 0
        counts = args.threads or [1, catalog["threads"], catalog["maxThreads"]]
        results = list(compare(call, catalog, args.model, args.repeat, counts))
        print(json.dumps(dict(warmupsPerProfile=1, results=results), indent=2, allow_nan=False))
        return int(any("error" in row for row in results))
    finally:
        post("account/logout", {})


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, ValueError, OSError, http.client.HTTPException) as exc:
        sys.exit(str(exc))
