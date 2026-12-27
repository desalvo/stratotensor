# SPDX-License-Identifier: EUPL-1.2
"""Matched resident CPU decode measurements, independent of server tokenization."""
import math
from statistics import median


def summarize(rows):
    if len(rows) != 4 or len(rows[0]["tokens"]) < 8:
        raise ValueError("need a warmup and three sustained completions")
    if any(row["tokens"] != rows[0]["tokens"] or row["cancelled"] or not row["resident"] for row in rows):
        raise ValueError("inconsistent CPU output")
    keys = ("decode_seconds", "first_token_seconds", "prefill_and_generate_seconds")
    if any(not math.isfinite(row[key]) or row[key] <= 0 for row in rows for key in keys):
        raise ValueError("invalid native timings")
    count = len(rows[0]["tokens"]) - 1
    rates = [count / row["decode_seconds"] for row in rows[1:]]
    return dict(tokens=rows[0]["tokens"], decodeTps=rates, medianDecodeTps=median(rates),
                medianFirstSeconds=median(row["first_token_seconds"] for row in rows[1:]),
                medianTotalSeconds=median(row["prefill_and_generate_seconds"] for row in rows[1:]))


def comparison(controls, candidate, threads):
    if len(controls) != 2 or any(c["tokens"] != candidate["tokens"] for c in controls):
        raise ValueError("different token IDs across CPU thread counts")
    best = max(c["medianDecodeTps"] for c in controls)
    drift = best / min(c["medianDecodeTps"] for c in controls) - 1
    ratio = candidate["medianDecodeTps"] / best
    regression = any(candidate[key] > 1.05 * min(c[key] for c in controls)
                     for key in ("medianFirstSeconds", "medianTotalSeconds"))
    return dict(oneThread=controls, parallel=candidate, threads=threads, decodeRatio=ratio,
                controlDrift=drift, parity=True, latencyRegression=regression,
                observedBenefit=threads > 1 and ratio >= 1.05 and drift <= 0.10 and not regression)
