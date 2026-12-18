#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Compare every vocabulary row on fixed continuations, outside speed trials."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import tempfile

from verified_decode import snapshot_model

SAMPLES = {
    "it": ("Alla fine del turno la ricercatrice confrontò i dati delle due antenne. "
           "La prima aveva registrato un segnale alle 03:17, ma la seconda era rimasta in silenzio. "
           "Prima di attribuire l'evento a una sorgente lontana, decise di misurare il ritardo "
           "degli orologi con un impulso di prova. Scoprì che il ricevitore era stato riavviato."),
    "en": ("A mirror on a moving train reflects a pulse of light back to a clock on the floor. "
           "An observer on the platform sees the light travel along two diagonal paths. "
           "The passenger measures a shorter path. Both observers agree on the speed of light, "
           "so their measurements of the elapsed time differ."),
    "code": ("def partition(records, limit):\n"
             "    small, large = [], []\n"
             "    for name, size in records:\n"
             "        if size <= limit:\n"
             "            small.append(name)\n"
             "        else:\n"
             "            large.append(name)\n"
             "    return sorted(small), sorted(large)\n"),
    "records": "\n".join(
        json.dumps({"sensor":f"R{i:02d}", "count":(i*137)%281, "state":"ready" if i%4 else "busy"})
        for i in range(14)),
}
PLANS = ("digit8","digit16")


def aggregate(samples):
    for case in samples.values():
        for key in PLANS:
            row = case[key]
            n = row["positions"]
            if not (n == case["tokens"]-1 > 0 and 0 <= row["changed"] <= n and
                    0 <= row["first_change"] <= n and bool(row["changed"]) == bool(row["first_change"]) and
                    row["mean_kl"] <= row["max_kl"]+1e-12 and
                    all(math.isfinite(x) and x >= 0 for x in row.values())):
                raise ValueError("invalid score")
        if case["digit8"]["reference_nll"] != case["digit16"]["reference_nll"]:
            raise ValueError("different references")
    result = {}
    for key in PLANS:
        rows = [case[key] for case in samples.values()]
        total = sum(r["positions"] for r in rows)
        result[key] = dict(positions=total, changed=sum(r["changed"] for r in rows),
                           max_kl=max(r["max_kl"] for r in rows),
                           max_abs_logit=max(r["max_abs_logit"] for r in rows))
        for field in ("mean_kl","reference_nll","candidate_nll"):
            result[key][field] = math.fsum(r["positions"]*r[field] for r in rows)/total
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model",type=Path)
    parser.add_argument("sha256")
    parser.add_argument("rust_bin",type=Path)
    parser.add_argument("decoder",type=Path)
    args = parser.parse_args()
    caps = json.loads(subprocess.check_output([args.decoder,"--packed-kernels"],timeout=20))
    kernel = "avx2" if caps["avx2"] else "scalar"
    with tempfile.TemporaryDirectory() as tmp:
        model, ref = Path(tmp)/"snapshot.gguf", Path(tmp)/"model.bin"
        snapshot_model(args.model,model,args.sha256)
        with ref.open("wb") as stream:
            subprocess.run([args.rust_bin/"strato-export-decoder",model,"512","--packed"],
                           stdout=stream,timeout=120,check=True)
        cases = {}
        for name, sample in SAMPLES.items():
            raw = sample.encode("utf-8")
            ids = subprocess.check_output([args.rust_bin/"strato-tokenize",model,"encode"],
                                          input=raw,timeout=60)
            score = json.loads(subprocess.check_output(
                [args.decoder,ref,"--audit-digits","--packed-kernel="+kernel],input=ids,timeout=240))
            if (score["protocol"],score["reference"],score["threads"],score["kernel"]) != (
                    "STRSCORE1","block",2,kernel):
                raise ValueError("wrong audit mode")
            cases[name] = dict(score,tokens=len(ids.split()),text_sha256=hashlib.sha256(raw).hexdigest())
        print(json.dumps(dict(model_sha256=args.sha256,context=512,cases=cases,ranking_eligible=False,
                              decoder_sha256=hashlib.sha256(args.decoder.read_bytes()).hexdigest(),
                              summary=aggregate(cases)),indent=2,allow_nan=False))


if __name__ == "__main__":
    main()
