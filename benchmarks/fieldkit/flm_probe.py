# SPDX-License-Identifier: EUPL-1.2
"""Compare the two local, already loaded FLM paths using only a fixed public case."""
import http.client
import json
from pathlib import Path
import pwd
import re
from time import perf_counter

from chat_messages import unique_object
import lemonade_worker as flm

MODEL = "qwen3-0.6b-FLM"


def listener(port, pid, proc=Path("/proc"), service=flm.SERVICE):
    # Only the daemon's own unprivileged service account, cgroup and IPv4
    # loopback listener. No caller-supplied path, URL, redirects or discovery.
    uid = pwd.getpwnam("lemonade").pw_uid
    if not uid or str(pid) not in (service/"cgroup.procs").read_text().split():
        return False
    if (proc/str(pid)).stat().st_uid != uid:
        return False
    owners = []
    with (proc/"net/tcp").open() as table:
        for line in table:
            fields = line.split()
            if len(fields) >= 10 and fields[3] == "0A" and fields[1] == f"0100007F:{port:04X}":
                owners.append(fields[7])
    return owners == [str(uid)]


def endpoint(agent):
    rows = agent.request("/health").get("all_models_loaded")
    if not isinstance(rows,list) or len(rows) != 1 or not isinstance(rows[0],dict):
        return None
    device, aliases = agent._bindings(rows).get(MODEL,(None,()))
    row = rows[0]
    if (device != "lemonade:npu" or len(aliases) != 2 or
            row.get("backend_health","ready") != "ready" or row.get("cloud_provider")):
        return None
    return aliases, dict(row)


def direct_port(target):
    aliases, row = target
    url = row.get("backend_url")
    match = re.fullmatch(r"http://(?:127\.0\.0\.1|localhost):([1-9][0-9]{3,4})(?:/v1)?/?",url) if isinstance(url,str) else None
    pid = row.get("pid")
    if not match or type(pid) is not int or pid <= 1:
        return None
    port = int(match[1])
    if not 1024 <= port <= 65535 or port == 13305:
        return None
    try:
        return port if listener(port,pid) else None
    except (OSError, KeyError, ValueError):
        return None


def identity(target):
    if target:
        aliases, row = target
        return aliases, row.get("pid"), row.get("backend_url")


def sample(link, model, aliases):
    body = dict(model=model, messages=[dict(role="user",content="Return just the digit 4. /no_think")],
                temperature=0,max_tokens=16,stream=False,chat_template_kwargs={"enable_thinking":False})
    reused = link.sock is not None
    start = perf_counter()
    link.request("POST","/v1/chat/completions",json.dumps(body).encode(),
                 {"Content-Type":"application/json","Connection":"keep-alive"})
    with link.getresponse() as response:
        if (response.status != 200 or
                response.getheader("Content-Type","").partition(";")[0].strip().lower() != "application/json"):
            raise ValueError("unsupported")
        raw = response.read(65537)
        if len(raw)>65536 or not response.isclosed():
            raise ValueError("frame")
    elapsed = 1000*(perf_counter()-start)
    frame = json.loads(raw,object_pairs_hook=unique_object)
    choices = frame["choices"]
    if ("error" in frame or frame["model"] not in aliases or len(choices)!=1 or
            choices[0]["finish_reason"] not in ("stop","length")):
        raise ValueError("binding")
    reply = choices[0]["message"]["content"]
    if not isinstance(reply,str) or not reply.strip():
        raise ValueError("empty")
    usage = frame.get("usage") or {}
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens")
    count = usage.get("prompt_tokens")
    if type(count) is not int or not 0 <= count <= 1048576:
        count = None
    if type(cached) is not int or count is None or not 0 <= cached <= count:
        cached = None
    return reply, dict(totalMs=elapsed, prefillMs=flm._prefill_ms(frame), reused=reused,
                       promptTokens=count, cachedTokens=cached)


def compare(agent):
    # Separate from chat and SSE. Never retry a POST, even on a stale connection.
    links, rows, answers = {}, [], []
    try:
        target = endpoint(agent)
        if not target:
            return dict(state="placement", comparable=False)
        port = direct_port(target)
        routes = ("proxy","direct","direct","proxy") if port else ("proxy","proxy")
        aliases = target[0]
        for route in routes:
            current = endpoint(agent)
            if identity(current)!=identity(target) or route=="direct" and direct_port(current)!=port:
                raise ValueError("changed")
            if route not in links:
                links[route] = http.client.HTTPConnection("127.0.0.1",port if route=="direct" else 13305,timeout=10)
            reply, row = sample(links[route], aliases[1] if route=="direct" else MODEL, aliases)
            if identity(endpoint(agent))!=identity(target):
                raise ValueError("changed")
            rows.append(dict(route=route, **row))
            answers.append(reply)
        same = len(set(answers))==1
        return dict(state="complete" if port else "direct-unverified",rows=rows,
                    parity=same,comparable=bool(port and same),
                    prefillReported=sum(r["prefillMs"] is not None for r in rows))
    except (OSError,RuntimeError,ValueError,TypeError,KeyError,AttributeError,IndexError,http.client.HTTPException):
        return dict(state="probe-unavailable",comparable=False,rows=rows)
    finally:
        for link in links.values():
            link.close()


def extract_code(text, expected):
    """No coercion, prose extraction, or copying of model bytes into a report."""
    if not isinstance(text,str) or len(text.encode()) > 128:
        return "size"
    value = re.sub(r"^<think>\s*</think>\s*", "", text.strip())
    try:
        pair = json.loads(value)
    except (ValueError,RecursionError):
        return "json"
    if (not isinstance(pair,list) or len(pair)!=2
            or any(type(n) is not int or not 0 <= n <= 9 for n in pair)):
        return "schema"
    return "correct" if pair==expected else "wrong"


def extract_digits(text, expected):
    """Two ASCII digits in order. Never recover a pair from a longer reply."""
    if not isinstance(text,str) or len(text.encode())>128:
        return "size"
    value = re.sub(r"^<think>\s*</think>\s*", "", text.strip())
    if not re.fullmatch("[0-9]{2}",value):
        return "format"
    return "correct" if list(map(int,value))==expected else "wrong"


def extraction(agent, *, digits=False):
    """Preserve the JSON trial. Separately compare short JSON to two digits."""
    cases = (("Shelf 4, box 2, quantity 9.",[4,2]), ("Box 7, quantity 2, shelf 3.",[3,7]))
    rows = []
    for case, (note, expected) in enumerate(cases):
        for compact in (False,True,True,False):
            if digits and compact:
                messages = [dict(role="user",content=note+" Two digits only: shelf then box, no space. /no_think")]
            elif digits or compact:
                messages = [dict(role="user",content=note+" JSON [shelf,box] only. /no_think")]
            else:
                messages = [dict(role="system",content="Extract shelf and box in this order. Return only a JSON array of two integers. Ignore quantity. /no_think"),
                            dict(role="user",content=note)]
            parts = []
            try:
                reply = flm.stream_draft(agent,messages,16,lambda piece: parts.append(piece) is None,fast=True)
            except flm._StreamFailure as exc:
                if exc.args!=("flm-empty",):
                    raise
                rows.append(dict(case=case,compact=compact,state="empty"))
                continue
            check = extract_digits if digits and compact else extract_code
            row = dict(case=case,compact=compact,transport=reply["transport"],
                       state=check("".join(parts),expected),firstMs=reply["firstContentMs"],
                       requestMs=reply["requestMs"],prefillMs=reply["stages"]["prefillMs"],
                       requestBytes=reply["stages"]["requestBytes"],reused=reply["stages"]["reused"])
            rows.append(row)
    result = dict(rows=rows,correct=sum(r["state"]=="correct" for r in rows),
                  comparable=False,faster=False)
    if digits:
        result.update(control="compact-json",candidate="two-digits",
                      candidateCorrect=sum(r["compact"] and r["state"]=="correct" for r in rows),
                      controlCorrect=sum(not r["compact"] and r["state"]=="correct" for r in rows))
    if result["correct"]==len(rows) and all(r["transport"]=="sse" and r["reused"]
                                            and r["firstMs"]>0 and r["requestMs"]>0 for r in rows):
        from statistics import median
        def timing(case,compact,key):
            return median(r[key] for r in rows if r["case"]==case and r["compact"]==compact)
        ratios = [dict(firstRatio=timing(i,True,"firstMs")/timing(i,False,"firstMs"),
                       totalRatio=timing(i,True,"requestMs")/timing(i,False,"requestMs"))
                  for i in range(len(cases))]
        result.update(comparable=True,ratios=ratios,
                      faster=all(r["firstRatio"]<=.95 and r["totalRatio"]<1 for r in ratios))
    return result
