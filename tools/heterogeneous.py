# SPDX-License-Identifier: EUPL-1.2
"""Bounded batches of independent local requests on already admitted workers."""
from concurrent.futures import CancelledError, ThreadPoolExecutor
from threading import Event


def execute(jobs, *, cancelled=None, serial=False):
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
    values = [None] * count
    stopped = Event()

    def drain(queue):
        for index, call in queue:
            if stopped.is_set():
                return
            try:
                if cancelled is not None and cancelled.is_set():
                    raise CancelledError()
                values[index] = call()
            except BaseException:
                stopped.set()
                raise

    if serial or len(lanes) == 1:
        drain(sorted(job for lane in lanes.values() for job in lane))
    else:
        with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
            futures = [pool.submit(drain, q) for q in lanes.values()]
            for future in futures:
                future.result()
    return values
