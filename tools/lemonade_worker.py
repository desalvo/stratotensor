# SPDX-License-Identifier: EUPL-1.2
"""Lemonade agent for local, already loaded models. No device inference from model names."""
import json
from pathlib import Path
import re
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

from reference_service import Unavailable
from studio_providers import LocalProvider


class Lemonade(LocalProvider):
    def inventory(self):
        rows = self.request("/health").get("all_models_loaded")
        if not isinstance(rows, list):
            raise Unavailable("invalid Lemonade inventory")
        result = {}
        for row in rows[:128]:
            if not isinstance(row, dict):
                continue
            name, device = row.get("model_name"), row.get("device")
            if (row.get("type") != "llm" or row.get("loaded") is not True or row.get("backend_alive") is not True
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
    elif op == "complete":
        print(json.dumps(agent.complete(**req)))
    else:
        sys.exit(1)
