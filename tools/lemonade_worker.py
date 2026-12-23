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
        rows = self.request("/health").get("all_models_loaded")
        if not isinstance(rows, list) or len(rows)>128:
            raise Unavailable("invalid Lemonade inventory")
        result = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            name, device = row.get("model_name"), row.get("device")
            if (row.get("status","ready") != "ready" or row.get("watchdog_reset") is True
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


def service_counters(group=SERVICE, proc=Path("/proc")):
    import os
    from activity import counters
    # Fixed systemd scope, same UID only. Deduplicate inherited DRM descriptors.
    clients = {}
    try:
        pids = (group/"cgroup.procs").read_text().split()
    except OSError:
        return clients
    if len(pids) > 512:
        return clients
    for pid in pids:
        if not pid.isdecimal():
            continue
        try:
            if (proc/pid).stat().st_uid != os.getuid():
                continue
            _, _, values = counters(pid, proc)
        except (OSError, ValueError, IndexError):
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


def draft_session():
    # Only a fixed local completion. No URL, model, administrative command
    # or chat identifier can be supplied over this private pipe.
    import time
    from chat_messages import pack_messages, unique_object
    agent = Lemonade("lemonade","http://127.0.0.1:13305/v1")

    def respond(raw):
        messages = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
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
        except (Unavailable,ValueError,TypeError,RecursionError,OSError):
            return 1
        finally:
            del raw


if __name__ == "__main__":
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
    elif op == "complete":
        print(json.dumps(agent.complete(**req)))
    else:
        sys.exit(1)
