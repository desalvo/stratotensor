# SPDX-License-Identifier: EUPL-1.2
"""Bounded batches of independent local requests on already admitted workers."""
from concurrent.futures import CancelledError, ThreadPoolExecutor
from threading import Event


def execute(jobs, *, cancelled=None, serial=False, first_gpu=None):
    """Run FIFO per backend, preserve submission order, never retry a call.

    Each entry is (backend, callable). One consumer owns each resident pipe.
    The caller owns model placement, thread budgets and any in-flight stop.
    """
    lanes = {}
    count = 0
    for device, call in jobs:
        if count == 32 or device not in ("cpu", "gpu", "npu") or not callable(call):
            raise ValueError("invalid or oversized local batch")
        lanes.setdefault(device, []).append((count, call))
        count += 1
    if not count:
        raise ValueError("empty batch")
    if first_gpu is not None and (serial or len(lanes.get("gpu", ())) != 1
                                  or not isinstance(first_gpu, Event) or first_gpu.is_set()):
        raise ValueError("need a fresh first-token gate and one GPU request")
    values = [None] * count
    stopped = Event()

    def drain(queue, device=None):
        if first_gpu is not None and device != "gpu":
            while not first_gpu.wait(.05):
                if stopped.is_set():
                    return
                if cancelled is not None and cancelled.is_set():
                    stopped.set()
                    raise CancelledError()
        if stopped.is_set():
            return
        for index, call in queue:
            if stopped.is_set():
                return
            try:
                if cancelled is not None and cancelled.is_set():
                    raise CancelledError()
                values[index] = call()
                if first_gpu is not None and device == "gpu" and not first_gpu.is_set():
                    raise RuntimeError("missing first token")
            except BaseException:
                stopped.set()
                raise

    if serial or len(lanes) == 1:
        drain(sorted(job for lane in lanes.values() for job in lane))
    else:
        with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
            futures = [pool.submit(drain, q, d) for d,q in lanes.items()]
            for future in futures:
                future.result()
    return values
