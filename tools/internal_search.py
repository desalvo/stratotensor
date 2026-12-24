# SPDX-License-Identifier: EUPL-1.2
"""Bounded private channel to the optional packaged engine. Never expose a URL."""
import json
from pathlib import Path
import socket
import stat
import subprocess
import tempfile

WORKER = Path("/usr/libexec/stratotensor-searxng/worker.py")


def installed():
    try:
        for path in (WORKER, *WORKER.parents):
            info = path.lstat()
            if (info.st_uid or info.st_mode & 0o022 or
                    not (stat.S_ISREG(info.st_mode) if path == WORKER else stat.S_ISDIR(info.st_mode))):
                return False
    except OSError:
        return False
    return True


def invoke(data):
    if not installed():
        raise ValueError("internal provider missing")
    raw = json.dumps(data, ensure_ascii=False).encode()
    if not 0 < len(raw) <= 2048:
        raise ValueError("internal request size")
    with tempfile.TemporaryDirectory(prefix="strato-search-") as home:
        return exchange(socket.socketpair(), home, raw)


def exchange(pair, home, raw):
    client, child = pair
    with client, child:
        client.settimeout(8)
        fd = child.fileno()
        with subprocess.Popen(["/usr/bin/python3", "-IB", str(WORKER), str(fd)],
                              env={"PATH":"/usr/bin:/bin", "HOME":home, "TMPDIR":home, "XDG_CACHE_HOME":home, "LANG":"C.UTF-8"},
                              cwd=home, pass_fds=(fd,), stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
            try:
                child.close()
                client.sendall(raw)
                client.shutdown(socket.SHUT_WR)
                with client.makefile("rb") as stream:
                    response = stream.read(65537)
                if proc.wait(timeout=2) or not 0 < len(response) <= 65536:
                    raise ValueError("internal provider failed")
                result = json.loads(response)
                if not isinstance(result, dict):
                    raise ValueError("invalid provider reply")
                return result
            except subprocess.TimeoutExpired as exc:
                raise TimeoutError("internal provider timeout") from exc
            finally:
                if proc.poll() is None:
                    proc.kill()


def status():
    if not installed():
        return {"installed":False, "ready":False}
    try:
        result = invoke({"action":"check"})
        return {"installed":True, "ready":result == {"ready":True, "engines":["google","bing"]}}
    except (ValueError, OSError, RecursionError):
        return {"installed":True, "ready":False}
