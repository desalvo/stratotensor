# SPDX-License-Identifier: EUPL-1.2
"""Lemonade agent for local models and administrative NPU operations. No device inference from model names."""
import json
from pathlib import Path
import re
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

from reference_service import Unavailable
from studio_providers import LocalProvider


SERVICE = Path("/sys/fs/cgroup/system.slice/lemond.service")


def service_memlock(group=SERVICE, proc=Path("/proc")):
    """Read the actual daemon's limits, never those of runuser or Studio."""
    try:
        pids = (group/"cgroup.procs").read_text().split()
        if len(pids)>512:
            return None
        found = []
        for pid in pids:
            if not pid.isdecimal():
                return None
            folder = proc/pid
            if (folder/"comm").read_text().strip() != "lemond":
                continue
            match = re.search(r"^Max locked memory\s+(\d+|unlimited)\s+(\d+|unlimited)\s+bytes\s*$",
                              (folder/"limits").read_text(), re.M)
            if not match:
                return None
            soft, hard = [int(x) if x.isdecimal() else x for x in match.groups()]
            found.append(dict(soft=soft, hard=hard, low=isinstance(soft,int) and soft < 100*1024**2))
        return found[0] if len(found)==1 else None
    except (OSError, ValueError):
        return None


# Only stable categories cross the admin boundary, never HTTP bodies or logs.
FAILURES = {
    "provider model or device changed":"placement",
    "requested model or device unavailable":"placement",
    "model placement changed":"placement",
    "NPU placement missing":"placement",
    "unexpected response model":"identity",
    "invalid provider response or missing usage":"usage",
    "empty NPU response":"empty",
    "provider rejected request":"rejected",
    "local provider unavailable":"unreachable",
    "unload model before deletion":"resident",
    "model is not removable":"not-removable",
    "deletion not confirmed":"unconfirmed",
    "unknown NPU model":"catalog",
}


class Lemonade(LocalProvider):
    def admin_result(self, operation, name):
        try:
            return self.manage_npu(operation,name)
        except Unavailable as exc:
            return dict(status="failed",reason=FAILURES.get(str(exc),"operation"))
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            return dict(status="failed",reason="catalog")

    def delete_flm(self, name):
        # /delete can unload models implicitly. Check raw health including busy,
        # loading and unhealthy entries that inventory() intentionally excludes.
        def catalog_entry():
            data = self.request("/models?show_all=true").get("data")
            if not isinstance(data,list):
                return None
            matches = [r for r in data if isinstance(r,dict) and r.get("id")==name]
            if len(matches)!=1:
                return None
            item = matches[0]
            key = item.get("checkpoint")
            if (item.get("recipe")!="flm" or item.get("user_registered") is not False
                    or item.get("cloud_provider") or not isinstance(key,str)
                    or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:+-]{0,159}",key)):
                return None
            return key,item.get("downloaded")

        entry = catalog_entry()
        if not entry or entry[1] is not True:
            raise Unavailable("model is not removable")
        rows = self.request("/health").get("all_models_loaded")
        if (not isinstance(rows,list) or len(rows)>128 or any(
                not isinstance(r,dict) or not r.get("model_name")
                or r["model_name"]==name or r.get("checkpoint")==entry[0] for r in rows)):
            raise Unavailable("unload model before deletion")
        result = self.request("/delete",dict(model_name=name))
        if result.get("status")!="success":
            raise Unavailable("deletion not confirmed")
        try:
            after = catalog_entry()
        except Unavailable as exc:
            raise Unavailable("deletion not confirmed") from exc
        if not after or after[0]!=entry[0] or after[1] is not False:
            raise Unavailable("deletion not confirmed")
        return dict(status="deleted",model=name)

    def inspect_npu(self):
        info = self.request("/system-info")
        npu = info.get("devices",{}).get("amd_npu",{})
        family = npu.get("family")
        report = dict(available=npu.get("available") is True,
                      family=family if family in ("XDNA","XDNA1","XDNA2","XDNA3") else "unknown",
                      memlock=service_memlock() if self.port==13305 else None,
                      recipes={}, models=[])
        if not report["available"]:
            return report
        for kind in ("flm","ryzenai-llm"):
            recipe = info.get("recipes",{}).get(kind,{})
            if kind in info.get("unavailable_recipes",[]):
                continue
            backends = recipe.get("backends",{})
            backend = recipe.get("default_backend") or "default"
            if kind=="flm":
                # Never turn the daemon's action text or a new GPU backend into an install request.
                if "npu" in backends:
                    backend = "npu"
                elif set(backends)!={"default"}:
                    continue
            if backend not in backends and len(backends)==1:
                backend = next(iter(backends))
            if not isinstance(backend,str) or not re.fullmatch(r"[a-z0-9_-]{1,48}",backend):
                continue
            state = backends.get(backend,{}).get("state")
            if state in ("installed","installable","update_available","update_required","action_required","unsupported"):
                report["recipes"][kind] = dict(backend=backend,state=state)
        if not any(r["state"] in ("installed","update_available") for r in report["recipes"].values()):
            return report
        rows = self.request("/models?show_all=true").get("data")
        if not isinstance(rows,list):
            raise Unavailable("invalid local model catalog")
        loaded = self.inventory()
        seen = set()
        for row in rows:
            if not isinstance(row,dict):
                continue
            key,kind = row.get("id"),row.get("recipe")
            labels = row.get("labels")
            if (not isinstance(key,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:+-]{0,159}",key)
                    or kind not in ("flm","ryzenai-llm") or row.get("user_registered") is not False
                    or report["recipes"].get(kind,{}).get("state") not in ("installed","update_available")
                    or not isinstance(labels,list) or not ("chat" in labels or "llm" in labels)
                    or row.get("cloud_provider")):
                continue
            if key in seen:
                raise Unavailable("ambiguous NPU model")
            seen.add(key)
            report["models"].append(dict(id=key,recipe=kind,downloaded=row.get("downloaded") is True,
                                         placement=loaded.get(key)))
        if len(report["models"])>512:
            raise Unavailable("too many NPU models")
        return report

    def verify_npu(self, name):
        device = self.inventory().get(name)
        if not device or "npu" not in device.partition(":")[2].split("|"):
            raise Unavailable("NPU placement missing")
        # No conversation, document or user credentials enter this probe.
        answer = self.complete(name, device, [dict(role="user",content="Count from one to twenty in English.")], 32)
        if not answer["text"].strip():
            raise Unavailable("empty NPU response")
        return dict(status="responded", model=name, device=device,
                    tokens=answer["native_generated_tokens"], seconds=answer["seconds"])

    def manage_npu(self, operation, name):
        # Resolve against a fresh server catalog. No URL, model path,
        # executable, shell arguments or arbitrary backend from Studio.
        report = self.inspect_npu()
        if operation=="install":
            recipe = report["recipes"].get(name,{})
            if name!="flm" or recipe.get("state") not in ("installable","update_required","update_available"):
                raise Unavailable("not installable")
            self.request("/install",dict(recipe=name,backend=recipe["backend"],stream=False))
            if self.inspect_npu()["recipes"].get(name,{}).get("state") not in ("installed","update_available"):
                raise Unavailable("backend not ready")
            return dict(status="installed")
        row = next((r for r in report["models"] if r["id"]==name),None)
        if not row:
            raise Unavailable("unknown NPU model")
        if operation=="delete":
            if row["placement"]:
                raise Unavailable("unload model before deletion")
            if row["recipe"]!="flm" or not row["downloaded"]:
                raise Unavailable("model is not removable")
            return self.delete_flm(name)
        if operation=="verify":
            if not row["placement"] or self.inventory().get(name) != row["placement"]:
                raise Unavailable("model placement changed")
            # A local administrator may see device counts when the plugin
            # identity has access. Never require extra privileges for Studio.
            sample = self.port==13305 and row.get("recipe")=="flm" and row["placement"]=="lemonade:npu"
            initial = device_commands() if sample else {}
            answer = self.verify_npu(name)
            if initial:
                delta = command_delta(initial,device_commands())
                if delta is not None:
                    answer["deviceCommands"] = delta
            return answer
        if operation=="unload":
            if not row["placement"] or "npu" not in row["placement"].split(":")[1].split("|"):
                raise Unavailable("not loaded on NPU")
            self.request("/unload",dict(model_name=name))
            if name in self.inventory():
                raise Unavailable("model still loaded")
            return dict(status="unloaded")
        if (operation not in ("load","download") or row["placement"] or
                (operation=="load" and not row["downloaded"])):
            raise Unavailable("explicit download or unload required")
        self.request("/load",dict(model_name=name))
        placement = self.inventory().get(name)
        if not placement or "npu" not in placement.partition(":")[2].split("|"):
            raise Unavailable("NPU placement missing")
        return dict(status="loaded",device=placement)

    def inventory(self):
        return {name: binding[0] for name,binding in Lemonade.bindings(self).items()}

    def binding(self, name):
        return self.bindings().get(name, (None, ()))

    def bindings(self):
        return Lemonade._bindings(self, self.request("/health").get("all_models_loaded"))

    def _bindings(self, rows, *, occupied=None):
        if not isinstance(rows, list) or len(rows)>128:
            raise Unavailable("invalid Lemonade inventory")
        result = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            name, device = row.get("model_name"), row.get("device")
            expected = "in_use" if row is occupied else "ready"
            if (row.get("status","ready") != expected or row.get("watchdog_reset") is True
                    or row.get("type") != "llm" or row.get("loaded") is not True or row.get("backend_alive") is not True
                    or not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:/+-]{0,159}", name)
                    or not isinstance(device, str) or not re.fullmatch(r"(cpu|gpu|npu)(\|(cpu|gpu|npu)){0,2}", device)):
                continue
            if name in result:
                raise Unavailable("ambiguous device")
            # Lemonade forwards FLM chat under its checkpoint tag. Accept only
            # that exact tag from the same ready NPU binding on both reads.
            names = (name,)
            checkpoint = row.get("checkpoint")
            if (row.get("recipe")=="flm" and device=="npu" and isinstance(checkpoint,str)
                    and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:+-]{0,159}", checkpoint)):
                names += (checkpoint,)
            result[name] = (self.kind + ":" + device, names)
        aliases = [names[1] for _,names in result.values() if len(names)==2 and names[1]!=names[0]]
        if set(aliases).intersection(result) or len(set(aliases))!=len(aliases):
            raise Unavailable("ambiguous checkpoint")
        return result


def service_counters(group=SERVICE, proc=Path("/proc"), *, diagnostics=None):
    flags = diagnostics if diagnostics is not None else set()
    import os
    from activity import counters
    # Fixed systemd scope, same UID only. Deduplicate inherited DRM descriptors.
    clients = {}
    try:
        pids = (group/"cgroup.procs").read_text().split()
    except FileNotFoundError:
        flags.add("cgroup-missing")
        return clients
    except OSError:
        flags.add("cgroup-unreadable")
        return clients
    if not pids:
        flags.add("cgroup-empty")
    if len(pids) > 512:
        flags.add("cgroup-limit")
        return clients
    for pid in pids:
        if not pid.isdecimal():
            continue
        try:
            if (proc/pid).stat().st_uid != os.getuid():
                flags.add("other-user")
                continue
            flags.add("service-user")
            if diagnostics is not None:
                try:
                    with (proc/pid/"comm").open() as comm:
                        if comm.read(32).strip().lower() in {"flm","flm-server","fastflowlm"}:
                            flags.add("flm-process")
                except (OSError, UnicodeError):
                    flags.add("comm-unavailable")
            _, _, values = counters(pid, proc, diagnostics=flags)
        except PermissionError:
            flags.add("proc-denied")
            continue
        except (OSError, ValueError, IndexError):
            flags.add("proc-unreadable")
            continue
        for key, ns in values.items():
            if key[0]=="npu" and key[1] in ("amdxdna","amdxdna_accel_driver"):
                clients[key] = max(clients.get(key,0),ns)
    return clients


def _command_snapshot(fd, query):
    """Linux amdxdna_accel.h GET_ARRAY, HW_CONTEXT_ALL, 64-byte hwctx prefix."""
    import array
    import struct
    # Fixed x86_64 Linux DRM_IOWR('d', 0x40 + 10, struct amdxdna_drm_get_array).
    # Read the common prefix only. The driver returns its actual stride and count.
    capacity = 256
    layout = struct.Struct("=4Iq5Q")
    buf = array.array("B", bytes(capacity*layout.size))
    req = bytearray(struct.pack("=IIIIQ",0,layout.size,capacity,0,buf.buffer_info()[0]))
    query(fd,0xc018644a,req,True)
    _,stride,count,_,_ = struct.unpack("=IIIIQ",req)
    if stride!=layout.size or not 0<count<capacity:
        return {}
    contexts = {}
    for entry in layout.iter_unpack(buf[:count*stride]):
        ctx,_,_,_,pid,submitted,completed,_,_,errors = entry
        if pid<=0 or errors or (pid,ctx) in contexts:
            return {}
        contexts[pid,ctx] = (submitted,completed)
    return contexts


def device_commands():
    # Device-wide, queried only in the local diagnostic tools. Linux can use
    # host PIDs even in LXC. Do not expose them or infer service ownership.
    import os
    import stat
    if sys.platform!="linux" or os.uname().machine!="x86_64":
        return {}
    import fcntl
    node = Path("/sys/class/accel/accel0")
    try:
        if (node/"device/driver").readlink().name!="amdxdna":
            return {}
        with open("/dev/accel/accel0","r+b",buffering=0) as f:
            s = os.fstat(f.fileno())
            if not stat.S_ISCHR(s.st_mode) or (node/"dev").read_text().strip()!=f"{os.major(s.st_rdev)}:{os.minor(s.st_rdev)}":
                return {}
            return _command_snapshot(f.fileno(),fcntl.ioctl)
    except (OSError,ValueError):
        return {}


def command_delta(before, after):
    if not before or before.keys()!=after.keys():
        return None
    if any(after[k][i]<v[i] for k,v in before.items() for i in (0,1)):
        return None
    submitted,completed = (sum(after[k][i]-v[i] for k,v in before.items()) for i in (0,1))
    return dict(scope="accel0",submitted=submitted,completed=completed)


def measure(agent, name, sample=service_counters, commands=device_commands):
    # Warm up so persistent clients exist before the first measurement.
    warmup = agent.verify_npu(name)
    runs = []
    for _ in range(3):
        before = sample()
        initial = commands()
        run = agent.verify_npu(name)
        delta = command_delta(initial,commands())
        after = sample()
        if run["device"] != warmup["device"]:
            raise Unavailable("model moved between runs")
        elapsed = ([after[k]-ns for k,ns in before.items()]
                   if before.keys()==after.keys() and all(after[k]>=v for k,v in before.items()) else [])
        runs.append(dict(tokens=run["tokens"], seconds=run["seconds"], deviceCommands=delta,
                         npuEngineMs=sum(elapsed)/1e6 if elapsed else None))
    observed = all(r["npuEngineMs"] and r["npuEngineMs"]>0 for r in runs)
    return dict(model=name, device=warmup["device"], scope="lemond.service",
                activity="observed" if observed else "inconclusive", runs=runs)


def check_cli():
    import argparse
    import os
    import pwd
    parser = argparse.ArgumentParser(description="Measure AMD XDNA activity during local Lemonade generation")
    parser.add_argument("--check-npu", required=True, metavar="LOADED_MODEL_ID")
    name = parser.parse_args().check_npu
    if os.getuid()==0 or pwd.getpwuid(os.getuid()).pw_name!="lemonade":
        parser.error("run as the lemonade service account")
    try:
        report = measure(Lemonade("lemonade","http://127.0.0.1:13305/v1"), name)
    except (Unavailable,OSError,ValueError):
        print(json.dumps(dict(activity="failed",error="Check loaded model, loopback and NPU placement")))
        return 1
    print(json.dumps(report,allow_nan=False))
    return 0 if report["activity"]=="observed" else 2


RESUME = Path("/var/lib/lemonade/.stratotensor-resume.json")


def resume_model(agent, action, path=RESUME, attempts=20, pause=None):
    """One local daemon, one clean stop, at most one load on the next start."""
    import os
    import stat
    import tempfile
    import time
    from chat_messages import unique_object

    def valid(record):
        return (isinstance(record, dict) and set(record) == {"model","recipe"}
                and record["recipe"] in ("flm","ryzenai-llm")
                and isinstance(record["model"],str)
                and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:+-]{0,159}",record["model"]))

    def residents():
        rows = agent.request("/health").get("all_models_loaded")
        if not isinstance(rows,list) or len(rows)>128 or any(not isinstance(r,dict) for r in rows):
            raise Unavailable("invalid local model inventory")
        # Never evict another LLM or an accelerator workload.
        return [r for r in rows if r.get("type")=="llm" or "npu" in str(r.get("device",""))]

    if os.environ.get("STRATO_NPU_RESUME","1") != "1":
        path.unlink(missing_ok=True)
        return "disabled"
    if action=="save":
        path.unlink(missing_ok=True)
        rows = residents()
        if len(rows)!=1:
            return "empty-or-ambiguous"
        row = rows[0]
        record = dict(model=row.get("model_name"),recipe=row.get("recipe"))
        if (not valid(record) or row.get("type")!="llm" or row.get("device")!="npu"
                or row.get("loaded") is not True or row.get("backend_alive") is not True
                or row.get("status")!="ready" or row.get("watchdog_reset") is True
                or agent.inventory().get(record["model"])!="lemonade:npu"):
            return "not-ready"
        with tempfile.NamedTemporaryFile("w",dir=path.parent,delete=False) as f:
            tmp=Path(f.name)
            try:
                json.dump(record,f)
                f.flush()
                os.fsync(f.fileno())
                os.replace(tmp,path)
            finally:
                tmp.unlink(missing_ok=True)
        return "saved"
    if action!="restore":
        raise ValueError("invalid action")
    try:
        info=path.lstat()
    except FileNotFoundError:
        return "nothing-saved"
    try:
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid()
                or info.st_mode & 0o077 or info.st_nlink!=1 or info.st_size>1024):
            return "invalid-state"
        with open(path,"rb",opener=lambda p,flags:os.open(p,flags|os.O_NOFOLLOW|os.O_NONBLOCK)) as f:
            record=json.loads(f.read(1025),object_pairs_hook=unique_object)
    finally:
        # Never reuse stale intent after a manual unload, crash or failed load.
        path.unlink(missing_ok=True)
    if not valid(record):
        return "invalid-state"
    for attempt in range(attempts):
        try:
            if residents():
                return "occupied"
            report=agent.inspect_npu()
            if report["available"]:
                break
        except (Unavailable,OSError):
            pass
        if attempt+1<attempts:
            (pause or time.sleep)(1)
    else:
        return "unavailable"
    model=record["model"]
    candidates=[m for m in report["models"] if m["id"]==model and m["recipe"]==record["recipe"]
                and m["downloaded"] and not m["placement"]]
    if len(candidates)!=1 or residents():
        return "not-eligible"
    # manage_npu resolves the local catalogue again and refuses missing weights.
    result=agent.manage_npu("load",model)
    if result.get("device")!="lemonade:npu":
        raise Unavailable("resume placement changed")
    return "restored"


def resume_cli(action):
    import signal
    # An I/O timeout is retryable during startup. The unit deadline is final.
    class Deadline(Exception):
        pass

    def deadline(*_):
        raise Deadline

    signal.signal(signal.SIGALRM,deadline)
    signal.alarm(8 if action=="save" else 75)
    try:
        result=resume_model(Lemonade("lemonade","http://127.0.0.1:13305/v1"),action)
    except Deadline:
        result="timeout"
    except (Unavailable,OSError,ValueError,TypeError,KeyError,AttributeError,RecursionError):
        result="failed"
    finally:
        signal.alarm(0)
    print("StratoTensor NPU resume",action,result)
    return 0


class _StreamFailure(Unavailable):
    """Only fixed protocol codes may cross the draft pipe."""


def confirm_stop(agent, model, binding):
    """FLM can still be releasing an interrupted request after socket close."""
    import time
    deadline=time.monotonic()+.5
    waited=False
    for delay in (.01,.02,.04,.08,.1,.1,.1,None):
        rows=agent.request("/health").get("all_models_loaded")
        if not isinstance(rows,list) or len(rows)>128:
            raise _StreamFailure("flm-placement")
        matches=[row for row in rows if isinstance(row,dict) and row.get("model_name")==model]
        if len(matches)!=1:
            raise _StreamFailure("flm-placement")
        row=matches[0]
        # Keep the existing default for older providers on the first read.
        # Once busy, require an explicit transition back to ready.
        status=row.get("status",None if waited else "ready")
        if status=="ready":
            if agent._bindings(rows).get(model)!=binding:
                raise _StreamFailure("flm-placement")
            if waited and time.monotonic()>deadline:
                raise _StreamFailure("flm-stop-timeout")
            return
        # Compare identity privately. Never expose in_use through inventory.
        if (status!="in_use" or len(binding[1])!=2 or row.get("watchdog_reset",False) is not False
                or agent._bindings(rows,occupied=row).get(model)!=binding):
            raise _StreamFailure("flm-placement")
        if delay is None or time.monotonic()+delay>deadline:
            raise _StreamFailure("flm-stop-timeout")
        time.sleep(delay)
        waited=True


def _draft_link(agent, binding, now):
    # Only the single-owner draft worker enables reuse. Reject a socket
    # closed by Lemonade during idle time. Never retry a submitted POST.
    import select
    cached = vars(agent).pop("_draft_http", None)
    if cached:
        link, stamp, original = cached
        try:
            if (binding == original and 0 <= now-stamp < 15 and link.sock is not None
                    and not select.select([link.sock], [], [], 0)[0]):
                return link
        except (OSError, ValueError):
            pass
        link.close()
    return agent.connection(180)


def _prefill_ms(frame):
    # Only a duration explicitly reported by this completion is admissible.
    # A server-wide stats endpoint cannot identify a concurrent request.
    usage = frame.get("usage")
    seconds = usage.get("prefill_duration_ttft") if isinstance(usage,dict) else None
    if type(seconds) in (int,float) and 0 <= seconds <= 200:
        return seconds * 1000
    detail = frame.get("timings")
    value = detail.get("prompt_ms") if isinstance(detail, dict) else None
    if type(value) in (int, float) and 0 <= value <= 200000:
        return value
    return None


def _trace_frame(trace, frame):
    # All fields are optional. Never reconstruct internal clocks from a
    # network round trip or poll a global last-completion endpoint.
    usage = frame.get("usage")
    if isinstance(usage, dict):
        n = usage.get("prompt_tokens")
        details = usage.get("prompt_tokens_details")
        cached = details.get("cached_tokens") if isinstance(details, dict) else None
        if type(n) is int and 0 < n <= 1048576:
            trace["promptTokens"] = n
            trace["cachedTokens"] = cached if type(cached) is int and 0 <= cached <= n else None
    timings = frame.get("timings")
    if isinstance(timings, dict):
        for key, source in (("serviceIngressMs","service_ingress_ms"), ("prefillEndMs","prefill_end_ms"),
                            ("internalFirstMs","first_token_ms"), ("queueMs","queue_ms"),
                            ("tokenizeMs","tokenize_ms"), ("serverPrefillMs","prompt_ms"),
                            ("firstSendMs","first_send_ms"), ("decodeMs","predicted_ms")):
            value = timings.get(source)
            if type(value) in (float,int) and 0 <= value <= 200000:
                trace[key] = value


def stream_draft(agent, messages, budget, deliver, *, fast=False, trace=None, binary_choice=False):
    """Restricted FLM chat. Only nonempty content deltas reach the private verifier."""
    import http.client
    import time
    from chat_messages import unique_object
    model="qwen3-0.6b-FLM"
    if type(budget) is not int or not 3<=budget<=256:
        raise ValueError("invalid stream budget")
    start=time.monotonic()
    binding=agent.binding(model)
    if binding[0]!="lemonade:npu":
        raise Unavailable("NPU placement missing")
    begin=time.monotonic()
    first=prefill=None
    if trace is not None:
        trace.update(firstEventMs=None, firstUsefulMs=None, promptTokens=None, cachedTokens=None,
                     serviceIngressMs=None, prefillEndMs=None, internalFirstMs=None, reasoningObserved=False,
                     queueMs=None, tokenizeMs=None, serverPrefillMs=None, firstSendMs=None, decodeMs=None)
    chunks=total=0
    tokens=None
    stopped=False
    def push(piece):
        nonlocal first,chunks,total,stopped
        if not isinstance(piece,str):
            raise ValueError("invalid text")
        if not piece:
            return
        total+=len(piece.encode())
        chunks+=1
        if total>4096 or chunks>512:
            raise ValueError("stream too large")
        if first is None:
            first=time.monotonic()-begin
        if trace is not None and piece.strip() and trace["firstUsefulMs"] is None:
            trace["firstUsefulMs"]=1000*(time.monotonic()-begin)
        stopped=not deliver(piece)

    body=dict(model=model,messages=messages,max_tokens=budget,temperature=0,stream=True)
    # This opt-in request never changes server configuration. Some
    # providers ignore template options. Measure the actual output separately.
    if fast:
        body["chat_template_kwargs"] = {"enable_thinking":False}
        body["stream_options"] = {"include_usage":True}
    if binary_choice:
        if not fast or trace is None or budget!=16:
            raise ValueError("isolated classification only")
        # No user-supplied grammar or provider settings. A server may ignore
        # this option. Only measured behaviour counts towards qualification.
        body["grammar"] = "root ::= [12]"
    payload=json.dumps(body,ensure_ascii=False,separators=(",",":")).encode()
    prepared=time.monotonic()
    link=_draft_link(agent,binding,begin)
    reused=link.sock is not None
    reusable=False
    response=None
    transport="sse"
    try:
        link.request("POST",agent.path+"/chat/completions",payload,
                     {"Content-Type":"application/json","Accept":"text/event-stream, application/json"})
        sent=time.monotonic()
        response=link.getresponse()
        headers=time.monotonic()
        kind=response.getheader("Content-Type","").partition(";")[0].strip().lower()
        if binary_choice and response.status in (400,415,422,501):
            raise _StreamFailure("grammar-unsupported")
        if response.status in (400,415,422,501):
            # One non-streaming retry only on explicit request rejection, never
            # after a delta or a broken stream. Keep legacy work bounded.
            link.close()
            result=agent.complete(model,binding[0],messages,min(16,budget))
            transport="fallback"
            tokens=result["native_generated_tokens"]
            push(result["text"])
        elif response.status!=200:
            raise Unavailable("provider rejected stream")
        elif kind=="application/json":
            raw=response.read(65537)
            if len(raw)>65536:
                raise ValueError("oversized JSON")
            record=json.loads(raw,object_pairs_hook=unique_object)
            if (record.get("model") not in binding[1] or "error" in record
                    or len(record["choices"])!=1 or record["choices"][0]["finish_reason"] not in ("stop","length")):
                raise ValueError("invalid buffered reply")
            tokens=record["usage"]["completion_tokens"]
            transport="json"
            prefill=_prefill_ms(record)
            if trace is not None:
                _trace_frame(trace,record)
            push(record["choices"][0]["message"]["content"])
        elif kind=="text/event-stream":
            finished=False
            received=0
            for _ in range(4096):
                raw=response.readline(65537)
                received+=len(raw)
                if len(raw)>65536 or received>1048576 or not raw:
                    raise ValueError("incomplete or oversized event stream")
                line=raw.strip()
                if not line or line.startswith((b":",b"event:",b"id:")):
                    continue
                if not line.startswith(b"data:"):
                    raise ValueError("invalid SSE")
                data=line[5:].strip()
                if data==b"[DONE]":
                    if not finished:
                        raise ValueError("missing finish")
                    break
                arrival=time.monotonic() if trace is not None else None
                record=json.loads(data.decode(),object_pairs_hook=unique_object)
                if "error" in record or record.get("model") not in binding[1]:
                    raise ValueError("unexpected stream model")
                if trace is not None:
                    if trace["firstEventMs"] is None:
                        trace["firstEventMs"]=1000*(arrival-begin)
                    _trace_frame(trace,record)
                reported=_prefill_ms(record)
                if reported is not None:
                    prefill=reported
                if record.get("usage") is not None:
                    value=record["usage"].get("completion_tokens")
                    if value is not None:
                        if type(value) is not int or not 0<=value<=budget:
                            raise ValueError("invalid usage")
                        tokens=value or None
                choices=record["choices"]
                if choices==[] and record.get("usage") is not None:
                    continue
                if (not isinstance(choices,list) or len(choices)!=1 or finished
                        or choices[0].get("index",0)!=0):
                    raise ValueError("invalid stream choices")
                choice=choices[0]
                delta=choice.get("delta",{})
                if not isinstance(delta,dict) or delta.get("tool_calls") or delta.get("function_call"):
                    raise ValueError("invalid delta")
                if trace is not None and (delta.get("reasoning_content") or delta.get("reasoning")):
                    trace["reasoningObserved"]=True
                reason=choice.get("finish_reason")
                if reason not in (None,"length","stop"):
                    raise ValueError("invalid finish")
                finished=reason is not None
                if delta.get("content") is not None:
                    push(delta["content"])
                    if stopped:
                        tokens=None
                        break
            else:
                raise ValueError("too many stream events")
        else:
            raise ValueError("unexpected stream format")
        # Reuse only a fully drained, strictly framed success. Unframed
        # and interrupted streams always retire their socket.
        if (getattr(agent,"keep_draft_http",False) is True and fast and not stopped and first is not None
                and transport=="sse" and not response.will_close and link.sock is not None
                and (response.chunked or response.length is not None and 0<=response.length<=8)):
            previous = link.sock.gettimeout()
            try:
                link.sock.settimeout(.05)
                reusable = not response.read(9).strip() and response.isclosed()
            except (OSError,http.client.HTTPException):
                reusable = False
            finally:
                if link.sock is not None:
                    link.sock.settimeout(previous)

    except http.client.HTTPException as exc:
        raise Unavailable("stream failed") from exc
    finally:
        if response is not None:
            response.close()
        if not reusable:
            link.close()
    end=time.monotonic()
    if first is None:
        raise _StreamFailure("flm-empty")
    if tokens is not None and (type(tokens) is not int or not 1<=tokens<=budget):
        raise _StreamFailure("flm-invalid-stream")
    if stopped and transport=="sse":
        confirm_stop(agent,model,binding)
    else:
        try:
            if agent.binding(model)!=binding:
                raise _StreamFailure("flm-placement")
        except BaseException:
            link.close()
            raise
        if reusable:
            agent._draft_http=(link,time.monotonic(),binding)
    return dict(transport=transport,firstContentMs=1000*first,chunks=chunks,
                requestMs=1000*(end-begin),placementMs=1000*((begin-start)+(time.monotonic()-end)),
                stages=dict(prepareMs=1000*(prepared-begin), sendMs=1000*(sent-prepared),
                            headersMs=1000*(headers-sent), contentMs=1000*max(0, first-(headers-begin)),
                            tailMs=1000*max(0, (end-begin)-first), prefillMs=prefill,
                            reused=reused, requestBytes=len(payload)),
                stopped=stopped,helperTokens=tokens)


def draft_session():
    # Only a fixed local completion. No URL, model, administrative command
    # or chat identifier can be supplied over this private pipe.
    import time
    from chat_messages import pack_messages, unique_object
    agent = Lemonade("lemonade","http://127.0.0.1:13305/v1")

    agent.keep_draft_http = True

    def emit(piece):
        print(json.dumps({"piece":piece}),flush=True)
        ack=sys.stdin.buffer.readline(6)
        if ack not in (b"next\n",b"stop\n"):
            raise ValueError("bad stream acknowledgement")
        return ack==b"next\n"

    def respond(raw):
        messages = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
        if type(messages) is dict and set(messages)=={"inspect"} and messages["inspect"] is True:
            print(json.dumps(agent.inspect_npu(),allow_nan=False),flush=True)
            return
        if isinstance(messages,dict) and set(messages) in ({"stream","messages"},{"stream","messages","fast"}):
            if "fast" in messages and messages["fast"] is not True:
                raise ValueError("invalid mode")
            pack_messages(messages["messages"])
            try:
                result=stream_draft(agent,messages["messages"],messages["stream"],emit,fast=messages.get("fast",False))
            except _StreamFailure as exc:
                print(json.dumps({"failure":exc.args[0]}),flush=True)
                raise
            except (Unavailable,OSError):
                print('{"failure":"flm-unavailable"}',flush=True)
                raise
            except (ValueError,TypeError,KeyError,AttributeError,IndexError,RecursionError):
                print('{"failure":"flm-invalid-stream"}',flush=True)
                raise
            print(json.dumps(result,allow_nan=False),flush=True)
            return
        pack_messages(messages)
        start = time.monotonic()
        # LocalProvider.complete already checks the exact model binding and
        # accelerator on both sides of the HTTP call, including FLM aliases.
        result = agent.complete("qwen3-0.6b-FLM","lemonade:npu",messages,16)
        result["placementMs"] = max(0,time.monotonic()-start-result["seconds"])*1000
        print(json.dumps(result,allow_nan=False),flush=True)

    print('{"protocol":"FLM-DRAFT-1"}',flush=True)
    while True:
        raw = sys.stdin.buffer.readline(131073)
        if not raw:
            return 0
        if len(raw)>131072 or not raw.endswith(b"\n"):
            return 1
        try:
            respond(raw)
        except (Unavailable,ValueError,TypeError,KeyError,AttributeError,IndexError,RecursionError,OSError):
            return 1
        finally:
            del raw


if __name__ == "__main__":
    if sys.argv[1:] in (["--save-npu"],["--restore-npu"]):
        sys.exit(resume_cli("save" if sys.argv[1]=="--save-npu" else "restore"))
    if sys.argv[1:]==["--draft-session"]:
        sys.exit(draft_session())
    if len(sys.argv)>1:
        sys.exit(check_cli())
    req = json.load(sys.stdin)
    agent = Lemonade("lemonade", req.pop("base"))
    op = req.pop("op")
    if op == "inventory":
        print(json.dumps(agent.inventory()))
    elif op == "inspect_npu":
        print(json.dumps(agent.inspect_npu()))
    elif op == "manage_npu":
        print(json.dumps(agent.admin_result(**req)))
    elif op == "bound-complete" and req.get("device") == "lemonade:npu":
        # LocalProvider.complete checks /health before and after generation.
        result = agent.complete(**req)
        print(json.dumps(dict(result, binding="bound-v1"), allow_nan=False))
    elif op == "complete":
        print(json.dumps(agent.complete(**req)))
    else:
        sys.exit(1)
