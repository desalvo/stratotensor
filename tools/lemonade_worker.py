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


class Lemonade(LocalProvider):
    def inspect_npu(self):
        info = self.request("/system-info")
        npu = info.get("devices",{}).get("amd_npu",{})
        family = npu.get("family")
        report = dict(available=npu.get("available") is True,
                      family=family if family in ("XDNA","XDNA1","XDNA2","XDNA3") else "unknown",
                      recipes={}, models=[])
        if not report["available"]:
            return report
        for kind in ("flm","ryzenai-llm"):
            recipe = info.get("recipes",{}).get(kind,{})
            if kind in info.get("unavailable_recipes",[]):
                continue
            backends = recipe.get("backends",{})
            backend = recipe.get("default_backend") or "default"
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
        rows = self.request("/health").get("all_models_loaded")
        if not isinstance(rows, list):
            raise Unavailable("invalid Lemonade inventory")
        result = {}
        for row in rows[:128]:
            if not isinstance(row, dict):
                continue
            name, device = row.get("model_name"), row.get("device")
            if (row.get("status","ready") != "ready" or row.get("watchdog_reset") is True
                    or row.get("type") != "llm" or row.get("loaded") is not True or row.get("backend_alive") is not True
                    or not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:/+-]{0,159}", name)
                    or not isinstance(device, str) or not re.fullmatch(r"(cpu|gpu|npu)(\|(cpu|gpu|npu)){0,2}", device)):
                continue
            if name in result and result[name] != self.kind + ":" + device:
                raise Unavailable("ambiguous device")
            result[name] = self.kind + ":" + device
        return result


if __name__ == "__main__":
    req = json.load(sys.stdin)
    agent = Lemonade("lemonade", req.pop("base"))
    op = req.pop("op")
    if op == "inventory":
        print(json.dumps(agent.inventory()))
    elif op == "inspect_npu":
        print(json.dumps(agent.inspect_npu()))
    elif op == "manage_npu":
        print(json.dumps(agent.manage_npu(**req)))
    elif op == "complete":
        print(json.dumps(agent.complete(**req)))
    else:
        sys.exit(1)
